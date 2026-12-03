"""9-Organ Human-Inspired Bio-Robot Digital Twin Physics Engine.

Models the full biological pipeline from oral mastication & saliva reflex
through esophageal peristalsis, gastric sieving, intestinal membrane absorption,
circulatory transport, MFC bio-electrochemical energy generation, 4-tier energy
storage/retrieval, elastic muscle drive, colon water recovery, and
Kalman-filtered thermotaxis.

Grounded in:
- Greenman et al. (2021), PMID: 34722640 (MFCTS thermotaxis & closed-loop load)
- Ieropoulos et al. (2012, 2025), PMID: 22674692, 40460712 (EcoBot MFCs)
- BioSRM / ChewBot / RoboGullet / SoGut (PMID: 41271317, 40778379, 41820339, 32559391)
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import math
import random
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class FeedstockSpec:
    """Physical and biochemical profile of a real food or waste feedstock."""

    key: str
    name: str
    category: str  # "Real Food" or "Waste Material"
    is_solid: bool
    initial_particle_mm: float
    cod_g_per_l: float
    hydrolysis_rate: float
    indigestible_frac: float
    conductivity_ms_cm: float
    biomass_boost: float
    color: str


FEEDSTOCKS: Dict[str, FeedstockSpec] = {
    "food_apple": FeedstockSpec(
        key="food_apple",
        name="Apple Chunks",
        category="Real Food",
        is_solid=True,
        initial_particle_mm=8.5,
        cod_g_per_l=19.0,
        hydrolysis_rate=0.060,
        indigestible_frac=0.14,
        conductivity_ms_cm=4.8,
        biomass_boost=0.04,
        color="#f97316",
    ),
    "food_bread": FeedstockSpec(
        key="food_bread",
        name="Bread / Starch",
        category="Real Food",
        is_solid=True,
        initial_particle_mm=9.5,
        cod_g_per_l=25.0,
        hydrolysis_rate=0.035,
        indigestible_frac=0.10,
        conductivity_ms_cm=4.0,
        biomass_boost=0.05,
        color="#eab308",
    ),
    "waste_food": FeedstockSpec(
        key="waste_food",
        name="Food Waste Slurry",
        category="Waste Material",
        is_solid=True,
        initial_particle_mm=5.0,
        cod_g_per_l=22.0,
        hydrolysis_rate=0.052,
        indigestible_frac=0.18,
        conductivity_ms_cm=7.5,
        biomass_boost=0.08,
        color="#84cc16",
    ),
    "waste_sludge": FeedstockSpec(
        key="waste_sludge",
        name="Anaerobic Sludge",
        category="Waste Material",
        is_solid=False,
        initial_particle_mm=1.2,
        cod_g_per_l=15.0,
        hydrolysis_rate=0.038,
        indigestible_frac=0.22,
        conductivity_ms_cm=8.8,
        biomass_boost=0.16,
        color="#a8a29e",
    ),
    "waste_urine": FeedstockSpec(
        key="waste_urine",
        name="Neat Urine",
        category="Waste Material",
        is_solid=False,
        initial_particle_mm=0.2,
        cod_g_per_l=11.5,
        hydrolysis_rate=0.095,
        indigestible_frac=0.03,
        conductivity_ms_cm=14.2,
        biomass_boost=0.05,
        color="#facc15",
    ),
}


class KalmanFilter1D:
    """1D Kalman filter matching PMID 34722640 (Q=0.01, R=0.1)."""

    def __init__(self, q: float = 0.01, r: float = 0.1, initial_x: float = 24.0) -> None:
        self.q = q
        self.r = r
        self.x = initial_x
        self.p = 1.0

    def update(self, measurement: float) -> float:
        self.p += self.q
        k = self.p / (self.p + self.r)
        self.x += k * (measurement - self.x)
        self.p *= 1.0 - k
        return self.x


@dataclass
class ArenaItem:
    """A food/waste item or thermal source in the 2D/3D arena."""

    item_id: int
    kind: str  # "food" or "heat"
    x: float
    y: float
    label: str
    color: str
    feedstock_key: Optional[str] = None
    amount_ml: float = 8.0
    temp_c: float = 72.0
    active: bool = True


@dataclass
class MFCTSSensorState:
    """State for one Microbial Fuel Cell Thermosensor (MFCTS-L or MFCTS-R)."""

    side: str
    temp_c: float = 25.0
    raw_mv: float = 24.0
    filtered_mv: float = 24.0
    load_ohm: float = 10000.0
    slope_mv_s: float = 0.0
    triggered: bool = False
    kf: KalmanFilter1D = field(default_factory=lambda: KalmanFilter1D(0.01, 0.1, 24.0))
    history_mv: deque = field(default_factory=lambda: deque(maxlen=60))


class EcoBotSimulation:
    """9-organ human-inspired digestive & thermotactic bio-robot simulation."""

    ARENA_WIDTH_M = 1.8
    ARENA_HEIGHT_M = 1.2
    RESERVOIR_CAPACITY_ML = 40.0
    WATER_TANK_CAP_ML = 30.0
    COLON_CAP_ML = 18.0
    AMBIENT_TEMP_C = 25.0
    ADC_STEP_MV = 0.0625
    SENSOR_HALF_ANGLE_RAD = math.radians(50.0)
    SENSOR_OFFSET_M = 0.06

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)
        self.reset()

    def reset(self) -> None:
        self.sim_time_s = 0.0
        self.speed_multiplier = 3.0
        self.paused = False

        # Robot kinematics
        self.x = 0.50
        self.y = 0.60
        self.heading = 0.12
        self.linear_vel = 0.0
        self.angular_vel = 0.0
        self.wheel_phase_l = 0.0
        self.wheel_phase_r = 0.0
        self.gait_phase = 0.0
        self.behavior_state = "FORAGING"
        self.thermotaxis_timer_s = 0.0
        self.thermotaxis_turn_dir = 1.0
        self.trail: deque = deque(maxlen=200)

        # Organ 1: Mouth (Teeth + Soft Tongue + Saliva Glands)
        self.mouth_active = False
        self.mouth_spec: Optional[FeedstockSpec] = None
        self.mouth_amount_ml = 0.0
        self.mouth_particle_mm = 0.0
        self.mouth_moisture = 0.0
        self.jaw_angle = 0.0
        self.tongue_pressure = 0.0
        self.saliva_spraying = False
        self.mouth_power_mw = 0.0

        # Organ 2: Esophagus (Peristaltic Bolus Transport)
        self.esophagus_active = False
        self.esophagus_spec: Optional[FeedstockSpec] = None
        self.esophagus_amount_ml = 0.0
        self.esophagus_pos = 0.0
        self.esophagus_power_mw = 0.0

        # Organ 3: Stomach (Soft Gastric Kneading + Pyloric Sieve)
        self.reservoir_ml = 22.0
        self.particulate_cod_g_l = 5.0
        self.dissolved_cod_g_l = 6.5
        self.effective_hydrolysis = 0.05
        self.indigestible_frac = 0.10
        self.stomach_ph = 6.75
        self.stomach_temp_c = 28.5
        self.stomach_power_mw = 0.04

        # Organ 4: Small Intestine (Villi / Hollow-Fiber Selective Absorption)
        self.intestine_flux_mg_s = 0.0
        self.blood_fuel_g_l = 6.2

        # Organ 5: Circulatory Loop (Peristaltic Pump)
        self.pump_rate_ul_min = 120.0
        self.conductivity_ms_cm = 9.2
        self.biofilm_activity = 0.92
        self.circulatory_power_mw = 0.08

        # Organ 6: Mitochondria (48-cell MFC Stack) + 4-Tier Storage
        self.stack_cells = 48
        self.stack_voltage_v = 2.65
        self.stack_power_mw = 2.45
        self.buffer_soc_pct = 62.0  # Tier 3: LiFePO4/NiMH muscle-glycogen equivalent
        self.cap_capacitance_f = 0.5  # Tier 4: Supercapacitor ATP equivalent
        self.cap_voltage_v = 2.35
        self.total_energy_mj = 0.0
        self.total_digested_mg_cod = 0.0
        self.total_ingested_ml = 22.0
        self.last_feed_name = "Neat Urine (Basal Medium)"

        # Organ 7: Compliant Elastic Muscles & Drive
        self.motor_active = True
        self.tendon_elastic_return_pct = 36.0
        self.drive_power_mw = 0.0

        # Organ 8: Colon & Kidneys (Water Recovery -> Salivary Tank + Waste Purge)
        self.water_tank_ml = 22.0
        self.water_recycled_ml = 0.0
        self.colon_waste_ml = 2.4
        self.purging_waste = False
        self.purge_timer_s = 0.0

        # Organ 9: Autonomic Nervous System & MFCTS Thermoreceptors
        self.closed_loop_stabilizer = True
        self.ref_voltage_mv = 24.0
        self.brain_power_mw = 0.09
        self.mfcts_left = MFCTSSensorState(side="L")
        self.mfcts_right = MFCTSSensorState(side="R")

        # Arena items
        self._next_item_id = 1
        self.items: List[ArenaItem] = []
        self.add_heat_source(1.36, 0.62, temp_c=74.0, label="Thermal Source")
        self.add_food_patch(0.92, 0.30, "waste_food", amount_ml=8.5)
        self.add_food_patch(0.86, 0.90, "food_apple", amount_ml=8.0)

        self.telemetry: deque = deque(maxlen=150)
        self._record_telemetry()

    def add_food_patch(
        self, x: float, y: float, feedstock_key: str, amount_ml: float = 8.0
    ) -> ArenaItem:
        spec = FEEDSTOCKS.get(feedstock_key, FEEDSTOCKS["waste_food"])
        item = ArenaItem(
            item_id=self._next_item_id,
            kind="food",
            x=max(0.10, min(self.ARENA_WIDTH_M - 0.10, x)),
            y=max(0.10, min(self.ARENA_HEIGHT_M - 0.10, y)),
            label=spec.name,
            color=spec.color,
            feedstock_key=spec.key,
            amount_ml=amount_ml,
        )
        self._next_item_id += 1
        self.items.append(item)
        return item

    def add_heat_source(
        self, x: float, y: float, temp_c: float = 74.0, label: str = "Thermal Source"
    ) -> ArenaItem:
        self.items = [it for it in self.items if it.kind != "heat"]
        item = ArenaItem(
            item_id=self._next_item_id,
            kind="heat",
            x=max(0.10, min(self.ARENA_WIDTH_M - 0.10, x)),
            y=max(0.10, min(self.ARENA_HEIGHT_M - 0.10, y)),
            label=label,
            color="#f43f5e",
            temp_c=temp_c,
            active=True,
        )
        self._next_item_id += 1
        self.items.append(item)
        return item

    def toggle_heat(self, active: Optional[bool] = None) -> bool:
        heat_items = [it for it in self.items if it.kind == "heat"]
        if not heat_items:
            it = self.add_heat_source(1.36, 0.62)
            if active is not None:
                it.active = active
            return it.active
        for it in heat_items:
            it.active = (not it.active) if active is None else active
        return heat_items[0].active

    def feed_mouth(self, feedstock_key: str, amount_ml: float = 8.5) -> FeedstockSpec:
        """Place real food or waste into the robot's Mouth (triggers tongue/saliva/chew)."""
        spec = FEEDSTOCKS.get(feedstock_key, FEEDSTOCKS["waste_food"])
        if self.mouth_active:
            # Fast-forward existing bolus into stomach if user feeds rapidly
            self._deposit_into_stomach(
                self.mouth_spec or spec, self.mouth_amount_ml
            )
        self.mouth_active = True
        self.mouth_spec = spec
        self.mouth_amount_ml = amount_ml
        self.mouth_particle_mm = spec.initial_particle_mm
        self.mouth_moisture = 0.20 if spec.is_solid else 0.90
        self.last_feed_name = f"{spec.name} ({spec.category})"
        return spec

    def purge_waste(self) -> float:
        """Flush accumulated indigestible solids from the Colon chamber."""
        purged = self.colon_waste_ml
        self.colon_waste_ml = 0.4
        self.purging_waste = True
        self.purge_timer_s = 1.8
        return purged

    def _deposit_into_stomach(self, spec: FeedstockSpec, volume_ml: float) -> None:
        added = min(volume_ml, max(2.0, self.RESERVOIR_CAPACITY_ML - self.reservoir_ml * 0.30))
        new_vol = min(self.RESERVOIR_CAPACITY_ML, self.reservoir_ml + added)
        blend = added / max(new_vol, 1e-6)
        self.reservoir_ml = new_vol
        solid_share = 0.68 if spec.is_solid else 0.25
        self.particulate_cod_g_l = (
            self.particulate_cod_g_l * (1.0 - blend) + spec.cod_g_per_l * solid_share * blend
        )
        self.dissolved_cod_g_l = (
            self.dissolved_cod_g_l * (1.0 - blend) + spec.cod_g_per_l * (1.0 - solid_share) * blend
        )
        self.effective_hydrolysis = (
            self.effective_hydrolysis * (1.0 - blend) + spec.hydrolysis_rate * blend
        )
        self.indigestible_frac = (
            self.indigestible_frac * (1.0 - blend) + spec.indigestible_frac * blend
        )
        self.conductivity_ms_cm = (
            self.conductivity_ms_cm * (1.0 - blend) + spec.conductivity_ms_cm * blend
        )
        self.biofilm_activity = min(1.35, self.biofilm_activity + spec.biomass_boost)
        self.total_ingested_ml += added
        self.last_feed_name = f"{spec.name} ({spec.category})"

    def sensor_world_positions(self) -> Tuple[Tuple[float, float], Tuple[float, float]]:
        la = self.heading + self.SENSOR_HALF_ANGLE_RAD
        ra = self.heading - self.SENSOR_HALF_ANGLE_RAD
        return (
            (self.x + self.SENSOR_OFFSET_M * math.cos(la), self.y + self.SENSOR_OFFSET_M * math.sin(la)),
            (self.x + self.SENSOR_OFFSET_M * math.cos(ra), self.y + self.SENSOR_OFFSET_M * math.sin(ra)),
        )

    def _local_temperature(self, px: float, py: float, nx: float, ny: float) -> float:
        temp = self.AMBIENT_TEMP_C
        for it in self.items:
            if it.kind == "heat" and it.active:
                dx = it.x - px
                dy = it.y - py
                dist = math.hypot(dx, dy)
                dir_dot = max(0.15, (dx * nx + dy * ny) / max(dist, 1e-4))
                rise = (it.temp_c - self.AMBIENT_TEMP_C) * 0.06 * dir_dot / (dist * dist + 0.018)
                temp += min(18.0, rise)
        return temp

    def _temp_activity_factor(self, temp_c: float) -> float:
        if temp_c <= 37.0:
            return 0.74 + 0.024 * (temp_c - self.AMBIENT_TEMP_C)
        return max(0.25, 1.02 - 0.035 * (temp_c - 37.0))

    def _update_mfcts(self, sensor: MFCTSSensorState, target_temp: float, dt: float) -> None:
        tau = 12.0 if target_temp > sensor.temp_c else 65.0
        sensor.temp_c += (target_temp - sensor.temp_c) * min(1.0, dt / tau)

        flow_factor = 0.85 + 0.25 * math.tanh((self.pump_rate_ul_min - 73.0) / 250.0)
        monod = self.blood_fuel_g_l / (1.8 + self.blood_fuel_g_l)
        delta_t = sensor.temp_c - self.AMBIENT_TEMP_C

        emf_mv = (32.0 * monod * self.biofilm_activity * flow_factor) + 1.65 * delta_t
        r_int = max(1200.0, 5200.0 / (0.4 + 0.08 * self.conductivity_ms_cm))
        ideal_mv = emf_mv * (sensor.load_ohm / (sensor.load_ohm + r_int))

        if self.closed_loop_stabilizer:
            err = self.ref_voltage_mv - ideal_mv
            sensor.load_ohm = max(
                300.0, min(18000.0, sensor.load_ohm + 0.7 * err * 90.0 * dt)
            )
            ideal_mv = emf_mv * (sensor.load_ohm / (sensor.load_ohm + r_int))

        noisy = ideal_mv + self._rng.gauss(0.0, 0.26)
        sensor.raw_mv = max(0.0, round(noisy / self.ADC_STEP_MV) * self.ADC_STEP_MV)
        sensor.filtered_mv = sensor.kf.update(sensor.raw_mv)
        sensor.history_mv.append((self.sim_time_s, sensor.filtered_mv))

        if len(sensor.history_mv) >= 8:
            t0, v0 = sensor.history_mv[0]
            t1, v1 = sensor.history_mv[-1]
            sensor.slope_mv_s = (v1 - v0) / max(t1 - t0, 1e-3)
        else:
            sensor.slope_mv_s = 0.0

        sensor.triggered = sensor.slope_mv_s > 0.032 or delta_t > 1.05

    def step(self, real_dt_s: float) -> None:
        if self.paused:
            return

        dt = max(0.01, min(0.25, real_dt_s)) * self.speed_multiplier
        self.sim_time_s += dt

        # --- ORGAN 1: Mouth (Soft Tongue Tactile -> Saliva Spray + Jaw Chewing) ---
        if self.mouth_active and self.mouth_spec is not None:
            self.jaw_angle = 0.22 + 0.20 * math.sin(self.sim_time_s * 5.0)
            self.tongue_pressure = 0.55 + 0.45 * math.sin(self.sim_time_s * 5.0 + 1.2)
            # Whenever tongue contacts dry/coarse food, trigger salivary micro-sprayers
            if self.mouth_moisture < 0.92 and self.tongue_pressure > 0.5 and self.water_tank_ml > 0.5:
                self.saliva_spraying = True
                saliva_used = min(self.water_tank_ml, 0.45 * dt)
                self.water_tank_ml -= saliva_used
                self.mouth_moisture = min(1.0, self.mouth_moisture + 0.35 * dt)
            else:
                self.saliva_spraying = False
            # Jaw reduces particle size faster once lubricated by saliva
            chew_rate = 1.45 * (0.4 + 0.8 * self.mouth_moisture)
            self.mouth_particle_mm = max(1.0, self.mouth_particle_mm - chew_rate * dt)
            self.mouth_power_mw = 0.22
            if self.mouth_particle_mm <= 1.25:
                # Bolus ready -> pass to Organ 2 (Esophagus)
                self.esophagus_active = True
                self.esophagus_spec = self.mouth_spec
                self.esophagus_amount_ml = self.mouth_amount_ml
                self.esophagus_pos = 0.0
                self.mouth_active = False
                self.saliva_spraying = False
                self.mouth_power_mw = 0.0
        else:
            self.jaw_angle = 0.04
            self.tongue_pressure = 0.0
            self.saliva_spraying = False
            self.mouth_power_mw = 0.0

        # --- ORGAN 2: Esophagus (Peristaltic Bolus Transport) ---
        if self.esophagus_active and self.esophagus_spec is not None:
            self.esophagus_pos += 0.42 * dt
            self.esophagus_power_mw = 0.06
            if self.esophagus_pos >= 1.0:
                self._deposit_into_stomach(self.esophagus_spec, self.esophagus_amount_ml)
                self.esophagus_active = False
                self.esophagus_pos = 0.0
                self.esophagus_power_mw = 0.0
        else:
            self.esophagus_power_mw = 0.0

        # --- ORGAN 3 & 4: Stomach Sieve + Small Intestine Selective Absorption ---
        pump_ml_s = (self.pump_rate_ul_min / 1000.0) / 60.0
        mixing_factor = 0.80 + 0.55 * min(1.0, pump_ml_s / 0.008)
        temp_factor = self._temp_activity_factor(self.stomach_temp_c)

        hydrolyzed = min(
            self.particulate_cod_g_l,
            self.particulate_cod_g_l * self.effective_hydrolysis * mixing_factor * dt,
        )
        self.particulate_cod_g_l -= hydrolyzed
        self.dissolved_cod_g_l += hydrolyzed * (1.0 - self.indigestible_frac * 0.25)

        # Intestine selective membrane transfers dissolved nutrients into blood loop
        transfer = (self.dissolved_cod_g_l - self.blood_fuel_g_l) * 0.25 * mixing_factor * dt
        self.dissolved_cod_g_l = max(0.0, self.dissolved_cod_g_l - transfer)
        self.blood_fuel_g_l = max(0.0, self.blood_fuel_g_l + transfer)
        self.intestine_flux_mg_s = max(0.0, transfer / max(dt, 1e-4)) * (self.reservoir_ml / 1000.0) * 1000.0

        # --- ORGAN 5 & 8: Colon Water Recovery & Indigestible Sludge ---
        if self.purge_timer_s > 0.0:
            self.purge_timer_s = max(0.0, self.purge_timer_s - dt)
            if self.purge_timer_s == 0.0:
                self.purging_waste = False

        if self.reservoir_ml > 12.0:
            reclaimed_water = min(0.08 * dt, self.WATER_TANK_CAP_ML - self.water_tank_ml)
            self.water_tank_ml += max(0.0, reclaimed_water)
            self.water_recycled_ml += max(0.0, reclaimed_water)

        sludge_gain = hydrolyzed * self.indigestible_frac * 0.03 * dt
        self.colon_waste_ml = min(self.COLON_CAP_ML, self.colon_waste_ml + sludge_gain)
        if self.colon_waste_ml >= self.COLON_CAP_ML * 0.92:
            self.purge_waste()

        # --- ORGAN 6: Mitochondria (48-cell MFC Stack) + 4-Tier Storage ---
        monod = self.blood_fuel_g_l / (1.5 + self.blood_fuel_g_l)
        consumed_g_l = min(
            self.blood_fuel_g_l,
            0.035 * monod * self.biofilm_activity * temp_factor * mixing_factor * dt,
        )
        self.blood_fuel_g_l -= consumed_g_l
        self.total_digested_mg_cod += consumed_g_l * (self.reservoir_ml / 1000.0) * 1000.0
        self.biofilm_activity = max(
            0.65, min(1.35, self.biofilm_activity + (0.008 * monod - 0.0012) * dt)
        )
        self.stomach_ph = max(
            5.6, min(7.6, 6.80 - 0.024 * self.dissolved_cod_g_l + 0.01 * self.conductivity_ms_cm)
        )

        total_cod = self.blood_fuel_g_l + 0.35 * self.dissolved_cod_g_l
        stack_ocv = 4.05 * (total_cod / (1.15 + total_cod)) * temp_factor * min(1.15, self.biofilm_activity)
        self.stack_voltage_v = stack_ocv * 0.78
        self.stack_power_mw = (self.stack_voltage_v ** 2) / 2.4 * (0.68 + 0.03 * self.conductivity_ms_cm)
        harvested_mj = self.stack_power_mw * dt
        self.total_energy_mj += harvested_mj

        # --- ORGAN 7 & 9: Organ Power Loads + 4-Tier Energy Retrieval ---
        self.circulatory_power_mw = 0.06 + 0.14 * ((self.pump_rate_ul_min - 73.0) / 427.0)
        self.stomach_power_mw = 0.05 if (self.particulate_cod_g_l > 0.2) else 0.02

        # Elastic tendon recovery cuts locomotion power by 36%
        raw_drive_mw = 1.85 if (self.motor_active and self.linear_vel > 0.005) else 0.0
        self.drive_power_mw = raw_drive_mw * (1.0 - self.tendon_elastic_return_pct / 100.0)

        total_draw_mw = (
            self.mouth_power_mw
            + self.esophagus_power_mw
            + self.stomach_power_mw
            + self.circulatory_power_mw
            + self.brain_power_mw
            + self.drive_power_mw
        )
        draw_mj = total_draw_mw * dt

        # Tier 3 (Buffer Battery) trickle-transfers to Tier 4 (ATP Supercapacitor) when needed
        cap_energy_mj = 0.5 * self.cap_capacitance_f * (self.cap_voltage_v ** 2) * 1000.0
        net_mj = harvested_mj - draw_mj
        if net_mj >= 0:
            # Excess splits: 65% to fast supercap, 35% into Tier 3 buffer
            cap_energy_mj += net_mj * 0.65
            self.buffer_soc_pct = min(100.0, self.buffer_soc_pct + (net_mj * 0.35) * 0.04)
        else:
            cap_energy_mj += net_mj
            if cap_energy_mj < 650.0 and self.buffer_soc_pct > 5.0:
                assist_mj = min(1.8 * dt, self.buffer_soc_pct * 2.0)
                cap_energy_mj += assist_mj
                self.buffer_soc_pct = max(0.0, self.buffer_soc_pct - assist_mj * 0.04)

        cap_energy_mj = max(80.0, min(2720.0, cap_energy_mj))
        self.cap_voltage_v = math.sqrt((2.0 * cap_energy_mj / 1000.0) / self.cap_capacitance_f)

        if self.cap_voltage_v < 1.15:
            self.motor_active = False
        elif self.cap_voltage_v > 1.50:
            self.motor_active = True

        # --- ORGAN 9: Update MFCTS Thermoreceptors ---
        (lx, ly), (rx, ry) = self.sensor_world_positions()
        la = self.heading + self.SENSOR_HALF_ANGLE_RAD
        ra = self.heading - self.SENSOR_HALF_ANGLE_RAD
        self._update_mfcts(self.mfcts_left, self._local_temperature(lx, ly, math.cos(la), math.sin(la)), dt)
        self._update_mfcts(self.mfcts_right, self._local_temperature(rx, ry, math.cos(ra), math.sin(ra)), dt)
        self.stomach_temp_c += (
            0.5 * (self.mfcts_left.temp_c + self.mfcts_right.temp_c) - self.stomach_temp_c
        ) * min(1.0, dt / 28.0)

        self._step_behavior_and_kinematics(dt, total_draw_mw)
        self._record_telemetry(total_draw_mw)

    def _step_behavior_and_kinematics(self, dt: float, total_draw_mw: float) -> None:
        if not self.motor_active:
            self.behavior_state = "DIGESTING / RECHARGING"
            self.linear_vel = 0.0
            self.angular_vel = 0.0
            return

        if self.mfcts_left.triggered or self.mfcts_right.triggered:
            self.thermotaxis_timer_s = 2.6
            if self.mfcts_left.filtered_mv + 0.05 * self.mfcts_left.temp_c >= (
                self.mfcts_right.filtered_mv + 0.05 * self.mfcts_right.temp_c
            ):
                self.thermotaxis_turn_dir = -1.0
            else:
                self.thermotaxis_turn_dir = 1.0

        if self.thermotaxis_timer_s > 0.0:
            self.thermotaxis_timer_s = max(0.0, self.thermotaxis_timer_s - dt)
            self.behavior_state = "THERMOTAXIS AVOIDANCE"
            self.linear_vel = 0.085
            self.angular_vel = self.thermotaxis_turn_dir * 1.18
        elif self.mouth_active:
            self.behavior_state = "CHEWING & SALIVATING"
            self.linear_vel = 0.025
            self.angular_vel = 0.0
        elif self.esophagus_active:
            self.behavior_state = "SWALLOWING BOLUS"
            self.linear_vel = 0.035
            self.angular_vel = 0.0
        elif self.purging_waste:
            self.behavior_state = "PURGING WASTE"
            self.linear_vel = 0.0
            self.angular_vel = 0.0
        else:
            food_items = [it for it in self.items if it.kind == "food" and it.active]
            if food_items:
                nearest = min(food_items, key=lambda it: (it.x - self.x) ** 2 + (it.y - self.y) ** 2)
                dx = nearest.x - self.x
                dy = nearest.y - self.y
                dist = math.hypot(dx, dy)
                if dist < 0.08:
                    self.feed_mouth(nearest.feedstock_key or "waste_food", nearest.amount_ml)
                    nearest.active = False
                    self.items = [it for it in self.items if it.active or it.kind == "heat"]
                    self.behavior_state = "CHEWING & SALIVATING"
                    self.linear_vel = 0.02
                    self.angular_vel = 0.0
                else:
                    self.behavior_state = "FORAGING"
                    desired = math.atan2(dy, dx)
                    angle_err = (desired - self.heading + math.pi) % (2 * math.pi) - math.pi
                    self.angular_vel = max(-1.3, min(1.3, 2.3 * angle_err))
                    self.linear_vel = 0.095
            else:
                self.behavior_state = "CRUISING / DIGESTING"
                self.linear_vel = 0.06
                self.angular_vel = 0.24 * math.sin(self.sim_time_s * 0.25)

        margin = 0.12
        if (
            self.x < margin
            or self.x > self.ARENA_WIDTH_M - margin
            or self.y < margin
            or self.y > self.ARENA_HEIGHT_M - margin
        ):
            center_angle = math.atan2(
                self.ARENA_HEIGHT_M * 0.5 - self.y,
                self.ARENA_WIDTH_M * 0.5 - self.x,
            )
            err = (center_angle - self.heading + math.pi) % (2 * math.pi) - math.pi
            self.angular_vel = max(-1.5, min(1.5, 2.8 * err))

        self.heading = (self.heading + self.angular_vel * dt) % (2 * math.pi)
        self.x = max(0.07, min(self.ARENA_WIDTH_M - 0.07, self.x + self.linear_vel * math.cos(self.heading) * dt))
        self.y = max(0.07, min(self.ARENA_HEIGHT_M - 0.07, self.y + self.linear_vel * math.sin(self.heading) * dt))

        self.wheel_phase_l += (self.linear_vel - 0.06 * self.angular_vel) * dt * 28.0
        self.wheel_phase_r += (self.linear_vel + 0.06 * self.angular_vel) * dt * 28.0
        self.gait_phase += self.linear_vel * dt * 22.0

        if not self.trail or math.hypot(self.x - self.trail[-1][0], self.y - self.trail[-1][1]) > 0.015:
            self.trail.append((self.x, self.y))

    def _record_telemetry(self, total_draw_mw: float = 0.25) -> None:
        self.telemetry.append(
            {
                "t": round(self.sim_time_s, 2),
                "l_raw": round(self.mfcts_left.raw_mv, 3),
                "l_filt": round(self.mfcts_left.filtered_mv, 3),
                "r_filt": round(self.mfcts_right.filtered_mv, 3),
                "power_mw": round(self.stack_power_mw, 3),
                "draw_mw": round(total_draw_mw, 3),
                "cap_v": round(self.cap_voltage_v, 3),
                "buffer_soc": round(self.buffer_soc_pct, 1),
                "cod": round(self.particulate_cod_g_l + self.dissolved_cod_g_l + self.blood_fuel_g_l, 2),
                "load_kohm": round(0.5 * (self.mfcts_left.load_ohm + self.mfcts_right.load_ohm) / 1000.0, 2),
            }
        )

    def to_dict(self) -> dict:
        (lx, ly), (rx, ry) = self.sensor_world_positions()
        total_cod = self.particulate_cod_g_l + self.dissolved_cod_g_l + self.blood_fuel_g_l
        total_draw_mw = (
            self.mouth_power_mw
            + self.esophagus_power_mw
            + self.stomach_power_mw
            + self.circulatory_power_mw
            + self.brain_power_mw
            + self.drive_power_mw
        )
        return {
            "sim_time_s": round(self.sim_time_s, 2),
            "speed_multiplier": self.speed_multiplier,
            "paused": self.paused,
            "arena": {"width_m": self.ARENA_WIDTH_M, "height_m": self.ARENA_HEIGHT_M},
            "robot": {
                "x": round(self.x, 4),
                "y": round(self.y, 4),
                "heading": round(self.heading, 4),
                "linear_vel": round(self.linear_vel, 3),
                "angular_vel": round(self.angular_vel, 3),
                "wheel_phase_l": round(self.wheel_phase_l, 2),
                "wheel_phase_r": round(self.wheel_phase_r, 2),
                "gait_phase": round(self.gait_phase, 2),
                "behavior_state": self.behavior_state,
                "motor_active": self.motor_active,
                "trail": [[round(px, 3), round(py, 3)] for px, py in self.trail],
                "sensor_l_xy": [round(lx, 4), round(ly, 4)],
                "sensor_r_xy": [round(rx, 4), round(ry, 4)],
            },
            "organs": {
                "mouth": {
                    "active": self.mouth_active,
                    "food_name": self.mouth_spec.name if self.mouth_spec else None,
                    "food_color": self.mouth_spec.color if self.mouth_spec else "#f97316",
                    "particle_mm": round(self.mouth_particle_mm, 2),
                    "moisture": round(self.mouth_moisture, 2),
                    "jaw_angle": round(self.jaw_angle, 3),
                    "tongue_pressure": round(self.tongue_pressure, 2),
                    "saliva_spraying": self.saliva_spraying,
                    "power_mw": round(self.mouth_power_mw, 3),
                },
                "esophagus": {
                    "active": self.esophagus_active,
                    "bolus_pos": round(self.esophagus_pos, 3),
                    "power_mw": round(self.esophagus_power_mw, 3),
                },
                "stomach": {
                    "volume_ml": round(self.reservoir_ml, 2),
                    "capacity_ml": self.RESERVOIR_CAPACITY_ML,
                    "particulate_cod": round(self.particulate_cod_g_l, 2),
                    "dissolved_cod": round(self.dissolved_cod_g_l, 2),
                    "ph": round(self.stomach_ph, 2),
                    "temp_c": round(self.stomach_temp_c, 2),
                    "power_mw": round(self.stomach_power_mw, 3),
                },
                "intestine": {
                    "absorption_mg_s": round(self.intestine_flux_mg_s, 3),
                    "blood_fuel_g_l": round(self.blood_fuel_g_l, 2),
                },
                "circulatory": {
                    "pump_rate_ul_min": round(self.pump_rate_ul_min, 1),
                    "conductivity_ms_cm": round(self.conductivity_ms_cm, 2),
                    "power_mw": round(self.circulatory_power_mw, 3),
                },
                "energy": {
                    "stack_cells": self.stack_cells,
                    "stack_voltage_v": round(self.stack_voltage_v, 3),
                    "stack_power_mw": round(self.stack_power_mw, 3),
                    "biofilm_activity": round(self.biofilm_activity, 3),
                    "total_cod_g_l": round(total_cod, 2),
                    "chemical_reserve_kj": round(total_cod * (self.reservoir_ml / 1000.0) * 14.5, 3),
                    "buffer_soc_pct": round(self.buffer_soc_pct, 1),
                    "cap_voltage_v": round(self.cap_voltage_v, 3),
                    "cap_energy_mj": round(0.5 * self.cap_capacitance_f * (self.cap_voltage_v ** 2) * 1000.0, 1),
                    "total_draw_mw": round(total_draw_mw, 3),
                    "net_power_mw": round(self.stack_power_mw - total_draw_mw, 3),
                    "total_energy_mj": round(self.total_energy_mj, 1),
                    "total_digested_mg_cod": round(self.total_digested_mg_cod, 1),
                    "last_feed_name": self.last_feed_name,
                },
                "muscles": {
                    "motor_active": self.motor_active,
                    "tendon_elastic_return_pct": self.tendon_elastic_return_pct,
                    "drive_power_mw": round(self.drive_power_mw, 3),
                },
                "colon": {
                    "water_tank_ml": round(self.water_tank_ml, 2),
                    "water_tank_cap_ml": self.WATER_TANK_CAP_ML,
                    "water_recycled_ml": round(self.water_recycled_ml, 2),
                    "waste_sludge_ml": round(self.colon_waste_ml, 2),
                    "colon_cap_ml": self.COLON_CAP_ML,
                    "purging": self.purging_waste,
                },
                "nervous": {
                    "closed_loop_stabilizer": self.closed_loop_stabilizer,
                    "power_mw": round(self.brain_power_mw, 3),
                    "hunger_pct": round(max(0.0, min(100.0, 100.0 - total_cod * 5.0)), 1),
                },
            },
            "sensors": {
                "left": {
                    "temp_c": round(self.mfcts_left.temp_c, 2),
                    "raw_mv": round(self.mfcts_left.raw_mv, 3),
                    "filtered_mv": round(self.mfcts_left.filtered_mv, 3),
                    "slope_mv_s": round(self.mfcts_left.slope_mv_s, 4),
                    "load_ohm": round(self.mfcts_left.load_ohm, 1),
                    "triggered": self.mfcts_left.triggered,
                },
                "right": {
                    "temp_c": round(self.mfcts_right.temp_c, 2),
                    "raw_mv": round(self.mfcts_right.raw_mv, 3),
                    "filtered_mv": round(self.mfcts_right.filtered_mv, 3),
                    "slope_mv_s": round(self.mfcts_right.slope_mv_s, 4),
                    "load_ohm": round(self.mfcts_right.load_ohm, 1),
                    "triggered": self.mfcts_right.triggered,
                },
            },
            "items": [
                {
                    "id": it.item_id,
                    "kind": it.kind,
                    "x": round(it.x, 3),
                    "y": round(it.y, 3),
                    "label": it.label,
                    "color": it.color,
                    "feedstock_key": it.feedstock_key,
                    "amount_ml": it.amount_ml,
                    "temp_c": it.temp_c,
                    "active": it.active,
                }
                for it in self.items
            ],
            "feedstocks": [
                {
                    "key": s.key,
                    "name": s.name,
                    "category": s.category,
                    "is_solid": s.is_solid,
                    "cod_g_per_l": s.cod_g_per_l,
                    "color": s.color,
                }
                for s in FEEDSTOCKS.values()
            ],
            "telemetry": list(self.telemetry),
        }

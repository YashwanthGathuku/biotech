"""Unit tests for the 9-organ EcoBot bio-robot simulation."""

import math
import unittest

from physics import EcoBotSimulation, KalmanFilter1D


class TestEcoBot9OrganSimulation(unittest.TestCase):
    def test_kalman_filter_smooths_step_noise(self) -> None:
        kf = KalmanFilter1D(q=0.01, r=0.1, initial_x=20.0)
        outs = [kf.update(v) for v in [26.0, 24.0, 25.5, 24.5, 25.2, 24.8, 25.0]]
        self.assertGreater(outs[-1], 23.0)
        self.assertLess(outs[-1], 26.0)

    def test_solid_food_triggers_tongue_saliva_chew_esophagus_and_stomach(self) -> None:
        sim = EcoBotSimulation(seed=42)
        initial_water = sim.water_tank_ml
        sim.feed_mouth("food_apple", amount_ml=9.0)
        self.assertTrue(sim.mouth_active)

        saw_saliva = False
        saw_esophagus = False
        for _ in range(90):
            sim.step(0.1)
            if sim.saliva_spraying:
                saw_saliva = True
            if sim.esophagus_active:
                saw_esophagus = True

        self.assertTrue(saw_saliva)
        self.assertTrue(saw_esophagus)
        self.assertGreater(sim.total_digested_mg_cod, 0.0)
        self.assertGreater(sim.water_recycled_ml, 0.0)
        self.assertGreater(sim.stack_power_mw, 1.0)
        self.assertLessEqual(sim.water_tank_ml, sim.WATER_TANK_CAP_ML)
        self.assertNotEqual(sim.water_tank_ml, initial_water)

    def test_asymmetric_heat_triggers_thermotaxis_away_from_source(self) -> None:
        sim = EcoBotSimulation(seed=7)
        sim.items = []
        sim.x = 0.60
        sim.y = 0.60
        sim.heading = 0.0
        sim.speed_multiplier = 4.0
        sim.add_heat_source(0.74, 0.69, temp_c=85.0)

        triggered = False
        for _ in range(15):
            sim.step(0.1)
            if sim.behavior_state == "THERMOTAXIS AVOIDANCE" and not triggered:
                triggered = True
                self.assertGreater(sim.mfcts_left.temp_c, sim.mfcts_right.temp_c)
                self.assertLess(sim.angular_vel, 0.0)

        self.assertTrue(triggered)
        self.assertGreater(sim.heading, math.pi)

    def test_waste_purge_and_stabilizer_bounds(self) -> None:
        sim = EcoBotSimulation(seed=3)
        sim.colon_waste_ml = 12.0
        purged = sim.purge_waste()
        self.assertAlmostEqual(purged, 12.0)
        self.assertTrue(sim.purging_waste)
        for _ in range(80):
            sim.step(0.1)
        self.assertGreaterEqual(sim.mfcts_left.load_ohm, 300.0)
        self.assertLessEqual(sim.mfcts_left.load_ohm, 18000.0)
        self.assertFalse(math.isnan(sim.cap_voltage_v))


if __name__ == "__main__":
    unittest.main()

import BioRobot.Common
import BioRobot.Kalman
import BioRobot.Stomach
import BioRobot.Digestion
import BioRobot.Electrochem
import BioRobot.Energy
import BioRobot.Homeostasis
import BioRobot.Arena

/-!
# Axiom Verification Harness (`BioRobot.AxiomCheck`)

Executes `#print axioms` on every main theorem across T1–T7 to confirm zero
`sorryAx` and zero custom axioms (depending only on standard Lean 4 core axioms
`[propext, Classical.choice, Quot.sound]` or no axioms at all).
-/

-- Common
#print axioms BioRobot.Common.clamp_bounds
#print axioms BioRobot.Common.convex_combo_bounds

-- T1: Kalman
#print axioms BioRobot.Kalman.kalmanPNext_eq_rational
#print axioms BioRobot.Kalman.kalmanGain_bounds
#print axioms BioRobot.Kalman.kalmanGain_bounds_nonneg
#print axioms BioRobot.Kalman.kalmanPNext_bounds
#print axioms BioRobot.Kalman.kalmanPNext_bounds_nonneg
#print axioms BioRobot.Kalman.kalmanXNext_convex_hull
#print axioms BioRobot.Kalman.kalman_riccati_fixed_point
#print axioms BioRobot.Kalman.kalman_riccati_contraction
#print axioms BioRobot.Kalman.kalman_riccati_monotone_below
#print axioms BioRobot.Kalman.kalman_concrete_p1
#print axioms BioRobot.Kalman.kalman_concrete_p1_lt_r
#print axioms BioRobot.Kalman.kalman_concrete_decidable

-- T2: Stomach
#print axioms BioRobot.Stomach.addedVol_bounds
#print axioms BioRobot.Stomach.nextReservoirMl_bounds
#print axioms BioRobot.Stomach.blendFactor_bounds
#print axioms BioRobot.Stomach.blendFactor_zero_empty
#print axioms BioRobot.Stomach.blendFactor_full_cap
#print axioms BioRobot.Stomach.solidShare_bounds
#print axioms BioRobot.Stomach.convexBlend_bounds
#print axioms BioRobot.Stomach.totalCod_blend_identity
#print axioms BioRobot.Stomach.totalCod_monotone_toward_feed
#print axioms BioRobot.Stomach.nextBiofilmOnDeposit_bounds
#print axioms BioRobot.Stomach.nextTotalIngested_nondecreasing

-- T3: Digestion
#print axioms BioRobot.Digestion.mixingFactor_bounds
#print axioms BioRobot.Digestion.hydrolyzedCod_bounds
#print axioms BioRobot.Digestion.cPartMid_nonneg
#print axioms BioRobot.Digestion.cDissMid_nonneg
#print axioms BioRobot.Digestion.cDissNext_nonneg
#print axioms BioRobot.Digestion.cBloodNext_nonneg
#print axioms BioRobot.Digestion.intestineFluxMgS_nonneg
#print axioms BioRobot.Digestion.exchangeAlpha_bounds
#print axioms BioRobot.Digestion.membrane_conservation
#print axioms BioRobot.Digestion.total_digestible_cod_balance

-- T4: Electrochem
#print axioms BioRobot.Electrochem.monod_nonneg
#print axioms BioRobot.Electrochem.monod_lt_one
#print axioms BioRobot.Electrochem.monod_mono
#print axioms BioRobot.Electrochem.monod_ks_instances
#print axioms BioRobot.Electrochem.nextBloodFuel_nonneg
#print axioms BioRobot.Electrochem.nextTotalDigestedMg_nondecreasing
#print axioms BioRobot.Electrochem.nextBiofilm_bounds
#print axioms BioRobot.Electrochem.nextStomachPh_bounds
#print axioms BioRobot.Electrochem.tempActivityFactor_bounds
#print axioms BioRobot.Electrochem.stackOcv_bounds
#print axioms BioRobot.Electrochem.stackOcv_step_bounds
#print axioms BioRobot.Electrochem.stackVoltage_bounds
#print axioms BioRobot.Electrochem.stackPower_nonneg

-- T5: Energy
#print axioms BioRobot.Energy.drivePower_eq
#print axioms BioRobot.Energy.drivePower_le_raw
#print axioms BioRobot.Energy.drivePower_reduction_exact
#print axioms BioRobot.Energy.drivePower_active_value
#print axioms BioRobot.Energy.nextCapEnergy_bounds
#print axioms BioRobot.Energy.nextBufferSoc_bounds
#print axioms BioRobot.Energy.capVoltageSq_eq
#print axioms BioRobot.Energy.capVoltageSq_inv
#print axioms BioRobot.Energy.capVoltageSq_bounds
#print axioms BioRobot.Energy.capVoltage_envelope_sq
#print axioms BioRobot.Energy.energy_conservation_surplus
#print axioms BioRobot.Energy.energy_conservation_deficit_assist
#print axioms BioRobot.Energy.energy_conservation_deficit_no_assist
#print axioms BioRobot.Energy.energy_conservation_unsaturated

-- T6: Homeostasis
#print axioms BioRobot.Homeostasis.waterAfterSaliva_bounds
#print axioms BioRobot.Homeostasis.nextWaterTank_bounds
#print axioms BioRobot.Homeostasis.nextWaterRecycled_nondecreasing
#print axioms BioRobot.Homeostasis.sludgeGain_nonneg
#print axioms BioRobot.Homeostasis.nextColonWaste_lt_purgeThresh
#print axioms BioRobot.Homeostasis.nextColonWaste_bounds
#print axioms BioRobot.Homeostasis.thermalLagUpdate_preserves_ge
#print axioms BioRobot.Homeostasis.heatSourceRise_bounds
#print axioms BioRobot.Homeostasis.mfctsTempNext_ge_ambient
#print axioms BioRobot.Homeostasis.stomachTempNext_ge_ambient
#print axioms BioRobot.Homeostasis.rInt_ge_1200
#print axioms BioRobot.Homeostasis.nextLoadOhm_closed_bounds
#print axioms BioRobot.Homeostasis.nextLoadOhm_bounds
#print axioms BioRobot.Homeostasis.voltageDivider_bounds

-- T7: Arena
#print axioms BioRobot.Arena.initPos_in_box
#print axioms BioRobot.Arena.nextPos_active_in_box
#print axioms BioRobot.Arena.nextPos_preserves_box
#print axioms BioRobot.Arena.nextPos_strict_interior

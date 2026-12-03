import BioRobot.Common

/-!
# T6: Water Tank, Colon Purge, Thermal Lag & MFCTS Load-Stabilizer Invariants
(`ecobot_sim/physics.py:164-166, 336-342, 377-387, 395-396, 403-411, 439-444, 501-509, 579-581`)

Formalizes water tank containment (`[0, 30]` mL) and monotonic recycled-water
accumulation, colon sludge bounds (`[0, 18]` mL) and unconditional post-step
auto-purge threshold (`< 1656/100`), thermal lag filter convexity preserving
`T ≥ 25` (required by T4), heat source rise `[0, 18]`, MFCTS internal resistance
`≥ 1200` Ohm, closed-loop load `[300, 18000]` Ohm, and voltage divider `(0, 15/16]`.
-/

namespace BioRobot.Homeostasis

open BioRobot.Common

def waterTankCap : Rat := 30

def salivaUsed (w dt : Rat) : Rat :=
  min w ((45 / 100) * dt)

def waterAfterSaliva (spray : Bool) (w dt : Rat) : Rat :=
  if spray then w - salivaUsed w dt else w

def reclaimedWater (wMid dt : Rat) : Rat :=
  max 0 (min ((8 / 100) * dt) (30 - wMid))

def waterAfterColon (recover : Bool) (wMid dt : Rat) : Rat :=
  if recover then wMid + reclaimedWater wMid dt else wMid

def nextWaterTank (spray recover : Bool) (w dt : Rat) : Rat :=
  waterAfterColon recover (waterAfterSaliva spray w dt) dt

def nextWaterRecycled (recover : Bool) (wRec wMid dt : Rat) : Rat :=
  if recover then wRec + reclaimedWater wMid dt else wRec

def colonCap : Rat := 18
def colonPurgeThresh : Rat := 18 * (92 / 100)
def colonResetMl : Rat := 4 / 10

def sludgeGain (hydrolyzed fInd dt : Rat) : Rat :=
  hydrolyzed * fInd * (3 / 100) * dt

def colonMid (vColon gain : Rat) : Rat :=
  min 18 (vColon + gain)

def nextColonWaste (vColon gain : Rat) : Rat :=
  let vMid := colonMid vColon gain
  if vMid ≥ colonPurgeThresh then colonResetMl else vMid

def thermalLagUpdate (tCur tTarget dt tau : Rat) : Rat :=
  tCur + (tTarget - tCur) * min 1 (dt / tau)

def mfctsTempNext (tSens tTarget dt : Rat) : Rat :=
  thermalLagUpdate tSens tTarget dt (if tTarget > tSens then 12 else 65)

def stomachTempNext (tStom tL tR dt : Rat) : Rat :=
  thermalLagUpdate tStom ((1 / 2) * (tL + tR)) dt 28

def heatSourceRise (tSrc distSq dirDot : Rat) : Rat :=
  min 18 ((tSrc - 25) * (6 / 100) * (max (15 / 100) dirDot) / (distSq + (18 / 1000)))

def rInt (sigma : Rat) : Rat :=
  max 1200 (5200 / ((4 / 10) + (8 / 100) * sigma))

def voltageDivider (rL rI : Rat) : Rat :=
  rL / (rL + rI)

def nextLoadOhm (closedLoop : Bool) (rL emf rI dt : Rat) : Rat :=
  if closedLoop then
    clamp (rL + (7 / 10) * (24 - emf * voltageDivider rL rI) * 90 * dt) 300 18000
  else
    rL

theorem waterAfterSaliva_bounds {w dt : Rat} (spray : Bool)
    (hw0 : 0 ≤ w) (hw1 : w ≤ 30) (hdt : 0 ≤ dt) :
    0 ≤ waterAfterSaliva spray w dt ∧ waterAfterSaliva spray w dt ≤ 30 := by
  cases spray <;> dsimp [waterAfterSaliva]
  · exact ⟨hw0, hw1⟩
  · have h45 : (0 : Rat) ≤ 45 / 100 := rat_div_nonneg (by decide) (by decide)
    have hmul : 0 ≤ (45 / 100) * dt := Rat.mul_nonneg h45 hdt
    dsimp [salivaUsed]
    rw [Rat.min_def]
    grind

theorem nextWaterTank_bounds {w dt : Rat} (spray recover : Bool)
    (hw0 : 0 ≤ w) (hw1 : w ≤ 30) (hdt : 0 ≤ dt) :
    0 ≤ nextWaterTank spray recover w dt ∧ nextWaterTank spray recover w dt ≤ 30 := by
  have hmid := waterAfterSaliva_bounds spray hw0 hw1 hdt
  dsimp [nextWaterTank, waterAfterColon, reclaimedWater]
  cases recover
  · exact hmid
  · dsimp
    rw [Rat.max_def, Rat.min_def]
    grind

theorem nextWaterRecycled_nondecreasing (recover : Bool) (wRec wMid dt : Rat) :
    wRec ≤ nextWaterRecycled recover wRec wMid dt := by
  cases recover <;> dsimp [nextWaterRecycled, reclaimedWater]
  · exact Rat.le_refl
  · rw [Rat.max_def]
    grind

theorem sludgeGain_nonneg {hydrolyzed fInd dt : Rat}
    (hh : 0 ≤ hydrolyzed) (hf : 0 ≤ fInd) (hdt : 0 ≤ dt) :
    0 ≤ sludgeGain hydrolyzed fInd dt := by
  dsimp [sludgeGain]
  have h3 : (0 : Rat) ≤ 3 / 100 := rat_div_nonneg (by decide) (by decide)
  exact Rat.mul_nonneg (Rat.mul_nonneg (Rat.mul_nonneg hh hf) h3) hdt

theorem nextColonWaste_lt_purgeThresh (vColon gain : Rat) :
    nextColonWaste vColon gain < 1656 / 100 := by
  have hthresh : colonPurgeThresh = 1656 / 100 := by
    dsimp [colonPurgeThresh]
    rw [Rat.div_def, Rat.div_def]
    grind
  have hreset : colonResetMl < 1656 / 100 := by
    dsimp [colonResetMl]
    rw [Rat.div_def, Rat.div_def]
    have h10 := Rat.mul_inv_cancel (10 : Rat) (by decide)
    have h100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
    have hpos : (0 : Rat) < (100 : Rat)⁻¹ := Rat.inv_pos.mpr (by decide)
    have hlt : (40 : Rat) * (100 : Rat)⁻¹ < 1656 * (100 : Rat)⁻¹ :=
      Rat.mul_lt_mul_of_pos_right (by decide) hpos
    grind
  dsimp [nextColonWaste]
  by_cases hge : colonMid vColon gain ≥ colonPurgeThresh
  · rw [if_pos hge]; exact hreset
  · rw [if_neg hge]; grind

theorem nextColonWaste_bounds {vColon gain : Rat} (hv : 0 ≤ vColon) (hg : 0 ≤ gain) :
    0 ≤ nextColonWaste vColon gain ∧
      nextColonWaste vColon gain < 1656 / 100 ∧
      nextColonWaste vColon gain ≤ 18 := by
  have hlt := nextColonWaste_lt_purgeThresh vColon gain
  have h1656 : (1656 : Rat) / 100 ≤ 18 := by
    rw [rat_div_le_iff (by decide)]; grind
  refine ⟨?_, hlt, by grind⟩
  dsimp [nextColonWaste]
  by_cases hge : colonMid vColon gain ≥ colonPurgeThresh
  · rw [if_pos hge]
    dsimp [colonResetMl]
    exact rat_div_nonneg (by decide) (by decide)
  · rw [if_neg hge]
    dsimp [colonMid]
    rw [Rat.min_def]
    grind

theorem thermalLagUpdate_preserves_ge {tCur tTarget dt tau L : Rat}
    (hdt : 0 ≤ dt) (htau : 0 < tau) (hcur : L ≤ tCur) (htar : L ≤ tTarget) :
    L ≤ thermalLagUpdate tCur tTarget dt tau := by
  have ha0 : 0 ≤ min 1 (dt / tau) := by
    have hdiv : 0 ≤ dt / tau := rat_div_nonneg hdt (Rat.le_of_lt htau)
    rw [Rat.min_def]; grind
  have ha1 : min 1 (dt / tau) ≤ 1 := by
    rw [Rat.min_def]; grind
  dsimp [thermalLagUpdate]
  have hEq : tCur + (tTarget - tCur) * min 1 (dt / tau) =
      tCur * (1 - min 1 (dt / tau)) + tTarget * min 1 (dt / tau) := by grind
  rw [hEq]
  have h1 : 0 ≤ (1 - min 1 (dt / tau)) * (tCur - L) :=
    Rat.mul_nonneg ((Rat.le_iff_sub_nonneg _ _).mp ha1) ((Rat.le_iff_sub_nonneg _ _).mp hcur)
  have h2 : 0 ≤ min 1 (dt / tau) * (tTarget - L) :=
    Rat.mul_nonneg ha0 ((Rat.le_iff_sub_nonneg _ _).mp htar)
  grind

theorem heatSourceRise_bounds {tSrc distSq dirDot : Rat}
    (ht : (25 : Rat) ≤ tSrc) (hd : 0 ≤ distSq) :
    0 ≤ heatSourceRise tSrc distSq dirDot ∧ heatSourceRise tSrc distSq dirDot ≤ 18 := by
  dsimp [heatSourceRise]
  have h6 : (0 : Rat) ≤ 6 / 100 := rat_div_nonneg (by decide) (by decide)
  have h15 : (0 : Rat) ≤ 15 / 100 := rat_div_nonneg (by decide) (by decide)
  have h18 : (0 : Rat) ≤ 18 / 1000 := rat_div_nonneg (by decide) (by decide)
  have hdir : 0 ≤ max (15 / 100) dirDot := by rw [Rat.max_def]; grind
  have hnum : 0 ≤ (tSrc - 25) * (6 / 100) * max (15 / 100) dirDot :=
    Rat.mul_nonneg (Rat.mul_nonneg (by grind) h6) hdir
  have hden : 0 ≤ distSq + 18 / 1000 := by grind
  have hq : 0 ≤ (tSrc - 25) * (6 / 100) * max (15 / 100) dirDot / (distSq + 18 / 1000) :=
    rat_div_nonneg hnum hden
  rw [Rat.min_def]
  grind

theorem mfctsTempNext_ge_ambient {tSens tTarget dt : Rat}
    (hdt : 0 ≤ dt) (hs : (25 : Rat) ≤ tSens) (ht : (25 : Rat) ≤ tTarget) :
    (25 : Rat) ≤ mfctsTempNext tSens tTarget dt := by
  dsimp [mfctsTempNext]
  by_cases hgt : tTarget > tSens
  · rw [if_pos hgt]
    exact thermalLagUpdate_preserves_ge hdt (by decide) hs ht
  · rw [if_neg hgt]
    exact thermalLagUpdate_preserves_ge hdt (by decide) hs ht

theorem stomachTempNext_ge_ambient {tStom tL tR dt : Rat}
    (hdt : 0 ≤ dt) (hst : (25 : Rat) ≤ tStom) (hl : (25 : Rat) ≤ tL) (hr : (25 : Rat) ≤ tR) :
    (25 : Rat) ≤ stomachTempNext tStom tL tR dt := by
  dsimp [stomachTempNext]
  have hhalf : (0 : Rat) ≤ 1 / 2 := rat_div_nonneg (by decide) (by decide)
  have havg : (25 : Rat) ≤ (1 / 2) * (tL + tR) := by
    have hsum : 50 ≤ tL + tR := by grind
    have hmul := Rat.mul_le_mul_of_nonneg_left hsum hhalf
    have h25 : (1 : Rat) / 2 * 50 = 25 := by
      rw [Rat.div_def]
      have h2 := Rat.mul_inv_cancel (2 : Rat) (by decide)
      grind
    grind
  exact thermalLagUpdate_preserves_ge hdt (by decide) hst havg

theorem rInt_ge_1200 (sigma : Rat) :
    1200 ≤ rInt sigma := by
  dsimp [rInt]
  rw [Rat.max_def]
  grind

theorem nextLoadOhm_closed_bounds (rL emf rI dt : Rat) :
    300 ≤ nextLoadOhm true rL emf rI dt ∧ nextLoadOhm true rL emf rI dt ≤ 18000 := by
  dsimp [nextLoadOhm]
  exact clamp_bounds _ 300 18000 (by decide)

theorem nextLoadOhm_bounds (closedLoop : Bool) (rL emf rI dt : Rat)
    (h : closedLoop = true ∨ (300 ≤ rL ∧ rL ≤ 18000)) :
    300 ≤ nextLoadOhm closedLoop rL emf rI dt ∧ nextLoadOhm closedLoop rL emf rI dt ≤ 18000 := by
  cases closedLoop
  · cases h with
    | inl hfalse => cases hfalse
    | inr hbounds =>
      dsimp [nextLoadOhm]
      exact hbounds
  · exact nextLoadOhm_closed_bounds rL emf rI dt

theorem voltageDivider_bounds {rL rI : Rat}
    (hlo : 300 ≤ rL) (hhi : rL ≤ 18000) (hri : 1200 ≤ rI) :
    0 < voltageDivider rL rI ∧ voltageDivider rL rI ≤ (15 / 16) := by
  dsimp [voltageDivider]
  have hrl_pos : 0 < rL := by grind
  have hden_pos : 0 < rL + rI := by grind
  refine ⟨rat_div_pos hrl_pos hden_pos, ?_⟩
  rw [rat_div_le_iff hden_pos]
  rw [Rat.div_def]
  have h16 := Rat.mul_inv_cancel (16 : Rat) (by decide)
  have hpos16 : (0 : Rat) < (16 : Rat)⁻¹ := Rat.inv_pos.mpr (by decide)
  have hle_num : 16 * rL ≤ 15 * (rL + rI) := by grind
  have hmul := Rat.mul_le_mul_of_nonneg_right hle_num (Rat.le_of_lt hpos16)
  grind

end BioRobot.Homeostasis

import BioRobot.Common

/-!
# T2: Stomach Reservoir & Convex Parameter Blending (`ecobot_sim/physics.py:163, 344-367`)

Formalizes `_deposit_into_stomach` capacity bounds (`0 ≤ V_res ≤ 40`),
convex blending weight `0 ≤ blend ≤ 1` (including `0/0`-free edge cases),
convex preservation of particulate/dissolved COD, hydrolysis rate, indigestible
fraction, and conductivity, plus total stomach COD monotonicity and biofilm bounds.
-/

namespace BioRobot.Stomach

open BioRobot.Common

def reservoirCapMl : Rat := 40

def addedVol (bolus vRes : Rat) : Rat :=
  min bolus (max 2 (40 - (30 / 100) * vRes))

def nextReservoirMl (bolus vRes : Rat) : Rat :=
  min 40 (vRes + addedVol bolus vRes)

def blendFactor (bolus vRes : Rat) : Rat :=
  addedVol bolus vRes / max (nextReservoirMl bolus vRes) (1 / 1000000)

def solidShare (isSolid : Bool) : Rat :=
  if isSolid then 68 / 100 else 25 / 100

def convexBlend (cur feedVal beta : Rat) : Rat :=
  cur * (1 - beta) + feedVal * beta

def nextParticulateCod (cPart specCod : Rat) (isSolid : Bool) (beta : Rat) : Rat :=
  convexBlend cPart (specCod * solidShare isSolid) beta

def nextDissolvedCod (cDiss specCod : Rat) (isSolid : Bool) (beta : Rat) : Rat :=
  convexBlend cDiss (specCod * (1 - solidShare isSolid)) beta

def nextHydrolysis (kHydro specK beta : Rat) : Rat :=
  convexBlend kHydro specK beta

def nextIndigestible (fInd specF beta : Rat) : Rat :=
  convexBlend fInd specF beta

def nextConductivity (sigma specSigma beta : Rat) : Rat :=
  convexBlend sigma specSigma beta

def nextBiofilmOnDeposit (biofilm bioBoost : Rat) : Rat :=
  min (135 / 100) (biofilm + bioBoost)

def nextTotalIngested (totalIngested bolus vRes : Rat) : Rat :=
  totalIngested + addedVol bolus vRes

theorem addedVol_bounds {bolus vRes : Rat} (hb : 0 ≤ bolus) (hv : 0 ≤ vRes) :
    0 ≤ addedVol bolus vRes ∧ addedVol bolus vRes ≤ 40 := by
  dsimp [addedVol]
  have h30 : (0 : Rat) ≤ 30 / 100 := rat_div_nonneg (by decide) (by decide)
  have hmul : (0 : Rat) ≤ (30 / 100) * vRes := Rat.mul_nonneg h30 hv
  rw [Rat.min_def, Rat.max_def]
  grind

theorem nextReservoirMl_bounds {bolus vRes : Rat} (hb : 0 ≤ bolus) (hv : 0 ≤ vRes) :
    0 ≤ nextReservoirMl bolus vRes ∧ nextReservoirMl bolus vRes ≤ 40 := by
  have ha := addedVol_bounds hb hv
  dsimp [nextReservoirMl]
  rw [Rat.min_def]
  grind

theorem blendFactor_bounds {bolus vRes : Rat} (hb : 0 ≤ bolus) (hv : 0 ≤ vRes) :
    0 ≤ blendFactor bolus vRes ∧ blendFactor bolus vRes ≤ 1 := by
  have ha := addedVol_bounds hb hv
  have heps : (0 : Rat) < 1 / 1000000 := rat_div_pos (by decide) (by decide)
  have hden_pos : 0 < max (nextReservoirMl bolus vRes) (1 / 1000000) := by
    rw [Rat.max_def]
    grind
  have ha_le_new : addedVol bolus vRes ≤ nextReservoirMl bolus vRes := by
    dsimp [nextReservoirMl]
    rw [Rat.min_def]
    grind
  have ha_le_den : addedVol bolus vRes ≤ max (nextReservoirMl bolus vRes) (1 / 1000000) := by
    rw [Rat.max_def]
    grind
  dsimp [blendFactor]
  refine ⟨rat_div_nonneg ha.1 (Rat.le_of_lt hden_pos), ?_⟩
  rw [rat_div_le_iff hden_pos]
  grind

theorem blendFactor_zero_empty : blendFactor 0 0 = 0 := by
  dsimp [blendFactor, nextReservoirMl, addedVol]
  have heps : (0 : Rat) < 1 / 1000000 := rat_div_pos (by decide) (by decide)
  rw [Rat.max_def, Rat.min_def]
  rw [Rat.div_def]
  grind

theorem blendFactor_full_cap : blendFactor 5 40 = 1 / 8 := by
  dsimp [blendFactor, nextReservoirMl, addedVol]
  have heps : (0 : Rat) < 1 / 1000000 := rat_div_pos (by decide) (by decide)
  have h30 : (30 : Rat) / 100 * 40 = 12 := by
    rw [Rat.div_def]
    have hinv := Rat.mul_inv_cancel (100 : Rat) (by decide)
    grind
  rw [h30]
  have hmax1 : max (2 : Rat) (40 - 12) = 28 := by rw [Rat.max_def]; grind
  rw [hmax1]
  have hmin1 : min (5 : Rat) 28 = 5 := by rw [Rat.min_def]; grind
  rw [hmin1]
  have hmin2 : min (40 : Rat) (40 + 5) = 40 := by rw [Rat.min_def]; grind
  rw [hmin2]
  have hmax2 : max (40 : Rat) (1 / 1000000) = 40 := by
    rw [Rat.max_def]
    have hle : (1 : Rat) / 1000000 ≤ 40 := by
      rw [rat_div_le_iff (by decide)]
      grind
    grind
  rw [hmax2]
  rw [Rat.div_def, Rat.div_def]
  have hinv40 := Rat.mul_inv_cancel (40 : Rat) (by decide)
  have hinv8 := Rat.mul_inv_cancel (8 : Rat) (by decide)
  grind

theorem solidShare_bounds (isSolid : Bool) :
    0 ≤ solidShare isSolid ∧ solidShare isSolid ≤ 1 := by
  cases isSolid <;> dsimp [solidShare]
  · refine ⟨rat_div_nonneg (by decide) (by decide), ?_⟩
    rw [rat_div_le_iff (by decide)]; grind
  · refine ⟨rat_div_nonneg (by decide) (by decide), ?_⟩
    rw [rat_div_le_iff (by decide)]; grind

theorem convexBlend_bounds {cur feedVal beta lo hi : Rat}
    (hb0 : 0 ≤ beta) (hb1 : beta ≤ 1)
    (hcur : lo ≤ cur ∧ cur ≤ hi) (hfeed : lo ≤ feedVal ∧ feedVal ≤ hi) :
    lo ≤ convexBlend cur feedVal beta ∧ convexBlend cur feedVal beta ≤ hi :=
  convex_combo_bounds hb0 hb1 hcur hfeed

theorem totalCod_blend_identity (cPart cDiss specCod : Rat) (isSolid : Bool) (beta : Rat) :
    nextParticulateCod cPart specCod isSolid beta +
      nextDissolvedCod cDiss specCod isSolid beta =
    convexBlend (cPart + cDiss) specCod beta := by
  dsimp [nextParticulateCod, nextDissolvedCod, convexBlend]
  grind

theorem totalCod_monotone_toward_feed {cPart cDiss specCod beta : Rat} (isSolid : Bool)
    (hb0 : 0 ≤ beta) (hb1 : beta ≤ 1) (hle : cPart + cDiss ≤ specCod) :
    cPart + cDiss ≤
        nextParticulateCod cPart specCod isSolid beta +
          nextDissolvedCod cDiss specCod isSolid beta ∧
      nextParticulateCod cPart specCod isSolid beta +
          nextDissolvedCod cDiss specCod isSolid beta ≤
        specCod := by
  rw [totalCod_blend_identity]
  exact convexBlend_bounds hb0 hb1 ⟨Rat.le_refl, hle⟩ ⟨hle, Rat.le_refl⟩

theorem nextBiofilmOnDeposit_bounds {biofilm bioBoost : Rat}
    (hbio : 65 / 100 ≤ biofilm) (hboost : 0 ≤ bioBoost) :
    65 / 100 ≤ nextBiofilmOnDeposit biofilm bioBoost ∧
      nextBiofilmOnDeposit biofilm bioBoost ≤ 135 / 100 := by
  dsimp [nextBiofilmOnDeposit]
  have h65_135 : (65 : Rat) / 100 ≤ 135 / 100 := by
    rw [Rat.div_def, Rat.div_def]
    have hinv : (0 : Rat) ≤ (100 : Rat)⁻¹ := Rat.le_of_lt (Rat.inv_pos.mpr (by decide))
    exact Rat.mul_le_mul_of_nonneg_right (by decide) hinv
  rw [Rat.min_def]
  grind

theorem nextTotalIngested_nondecreasing {totalIngested bolus vRes : Rat}
    (hb : 0 ≤ bolus) (hv : 0 ≤ vRes) :
    totalIngested ≤ nextTotalIngested totalIngested bolus vRes := by
  have ha := addedVol_bounds hb hv
  dsimp [nextTotalIngested]
  grind

end BioRobot.Stomach

import BioRobot.Common

/-!
# T4: Bioelectrochemical MFC Stack, Monod Kinetics, Biofilm & Thermal Bounds
(`ecobot_sim/physics.py:166, 389-392, 399, 512-529`)

Formalizes Monod saturation (`[0, 1)`) and monotonicity across all three
distinct $K_s$ constants (`3/2`, `115/100`, `9/5`), fuel consumption non-negativity,
biofilm (`[65/100, 135/100]`) and pH (`[56/10, 76/10]`) clamping, thermal
activity factor (`[25/100, 1028/1000]` for `T ≥ 25`), exact 48-cell MFC stack
OCV (`< 478791/100000`) and voltage (`< 18672849/5000000`) bounds, and non-negative power.
-/

namespace BioRobot.Electrochem

open BioRobot.Common

def ambientTempC : Rat := 25

def tempActivityFactor (T : Rat) : Rat :=
  if T ≤ 37 then
    (74 / 100) + (24 / 1000) * (T - 25)
  else
    max (25 / 100) ((102 / 100) - (35 / 1000) * (T - 37))

def monod (c ks : Rat) : Rat := c / (ks + c)

def consumedFuel (cBlood biofilm tempFactor mixingFactor dt : Rat) : Rat :=
  min cBlood ((35 / 1000) * monod cBlood (3 / 2) * biofilm * tempFactor * mixingFactor * dt)

def nextBloodFuel (cBlood biofilm tempFactor mixingFactor dt : Rat) : Rat :=
  cBlood - consumedFuel cBlood biofilm tempFactor mixingFactor dt

def nextTotalDigestedMg (mDigested consumed vRes : Rat) : Rat :=
  mDigested + consumed * (vRes / 1000) * 1000

def nextBiofilm (biofilm cBlood dt : Rat) : Rat :=
  clamp (biofilm + ((8 / 1000) * monod cBlood (3 / 2) - (12 / 10000)) * dt)
    (65 / 100) (135 / 100)

def nextStomachPh (cDiss sigma : Rat) : Rat :=
  clamp ((680 / 100) - (24 / 1000) * cDiss + (1 / 100) * sigma) (56 / 10) (76 / 10)

def totalCod (cBlood cDiss : Rat) : Rat :=
  cBlood + (35 / 100) * cDiss

def stackOcv (cBlood cDiss tempC biofilm : Rat) : Rat :=
  (405 / 100) * monod (totalCod cBlood cDiss) (115 / 100) *
    tempActivityFactor tempC * min (115 / 100) biofilm

def stackVoltage (cBlood cDiss tempC biofilm : Rat) : Rat :=
  stackOcv cBlood cDiss tempC biofilm * (78 / 100)

def stackPower (vStack sigma : Rat) : Rat :=
  (vStack * vStack) / (24 / 10) * ((68 / 100) + (3 / 100) * sigma)

theorem monod_nonneg {c ks : Rat} (hc : 0 ≤ c) (hks : 0 < ks) :
    0 ≤ monod c ks := by
  dsimp [monod]
  exact rat_div_nonneg hc (by grind)

theorem monod_lt_one {c ks : Rat} (hc : 0 ≤ c) (hks : 0 < ks) :
    monod c ks < 1 := by
  dsimp [monod]
  have hden : 0 < ks + c := by grind
  rw [Rat.div_lt_iff hden]
  grind

theorem monod_mono {c₁ c₂ ks : Rat} (hc1 : 0 ≤ c₁) (hle : c₁ ≤ c₂) (hks : 0 < ks) :
    monod c₁ ks ≤ monod c₂ ks := by
  dsimp [monod]
  have hd1 : 0 < ks + c₁ := by grind
  have hd2 : 0 < ks + c₂ := by grind
  have hprod_pos : 0 < (ks + c₁) * (ks + c₂) := Rat.mul_pos hd1 hd2
  apply Rat.le_of_mul_le_mul_right _ hprod_pos
  have hlhs : c₁ / (ks + c₁) * ((ks + c₁) * (ks + c₂)) = c₁ * (ks + c₂) := by
    rw [Rat.div_def]
    have hinv1 := Rat.mul_inv_cancel _ (show ks + c₁ ≠ 0 by grind)
    grind
  have hrhs : c₂ / (ks + c₂) * ((ks + c₁) * (ks + c₂)) = c₂ * (ks + c₁) := by
    rw [Rat.div_def]
    have hinv2 := Rat.mul_inv_cancel _ (show ks + c₂ ≠ 0 by grind)
    grind
  rw [hlhs, hrhs]
  have hdiff : 0 ≤ ks * (c₂ - c₁) := Rat.mul_nonneg (Rat.le_of_lt hks) (by grind)
  grind

theorem monod_ks_instances {c : Rat} (hc : 0 ≤ c) :
    (0 ≤ monod c (3 / 2) ∧ monod c (3 / 2) < 1) ∧
    (0 ≤ monod c (115 / 100) ∧ monod c (115 / 100) < 1) ∧
    (0 ≤ monod c (9 / 5) ∧ monod c (9 / 5) < 1) := by
  have h1 : (0 : Rat) < 3 / 2 := rat_div_pos (by decide) (by decide)
  have h2 : (0 : Rat) < 115 / 100 := rat_div_pos (by decide) (by decide)
  have h3 : (0 : Rat) < 9 / 5 := rat_div_pos (by decide) (by decide)
  exact ⟨⟨monod_nonneg hc h1, monod_lt_one hc h1⟩,
         ⟨monod_nonneg hc h2, monod_lt_one hc h2⟩,
         ⟨monod_nonneg hc h3, monod_lt_one hc h3⟩⟩

theorem nextBloodFuel_nonneg (cBlood biofilm tempFactor mixingFactor dt : Rat) :
    0 ≤ nextBloodFuel cBlood biofilm tempFactor mixingFactor dt := by
  dsimp [nextBloodFuel, consumedFuel]
  rw [Rat.min_def]
  grind

theorem nextTotalDigestedMg_nondecreasing {mDigested consumed vRes : Rat}
    (hc : 0 ≤ consumed) (hv : 0 ≤ vRes) :
    mDigested ≤ nextTotalDigestedMg mDigested consumed vRes := by
  dsimp [nextTotalDigestedMg]
  have hvol : 0 ≤ vRes / 1000 := rat_div_nonneg hv (by decide)
  have hmul : 0 ≤ consumed * (vRes / 1000) * 1000 :=
    Rat.mul_nonneg (Rat.mul_nonneg hc hvol) (by decide)
  grind

theorem nextBiofilm_bounds (biofilm cBlood dt : Rat) :
    (65 / 100) ≤ nextBiofilm biofilm cBlood dt ∧
      nextBiofilm biofilm cBlood dt ≤ (135 / 100) := by
  dsimp [nextBiofilm]
  apply clamp_bounds
  rw [Rat.div_def, Rat.div_def]
  have hinv : (0 : Rat) ≤ (100 : Rat)⁻¹ := Rat.le_of_lt (Rat.inv_pos.mpr (by decide))
  exact Rat.mul_le_mul_of_nonneg_right (by decide) hinv

theorem nextStomachPh_bounds (cDiss sigma : Rat) :
    (56 / 10) ≤ nextStomachPh cDiss sigma ∧ nextStomachPh cDiss sigma ≤ (76 / 10) := by
  dsimp [nextStomachPh]
  apply clamp_bounds
  rw [Rat.div_def, Rat.div_def]
  have hinv : (0 : Rat) ≤ (10 : Rat)⁻¹ := Rat.le_of_lt (Rat.inv_pos.mpr (by decide))
  exact Rat.mul_le_mul_of_nonneg_right (by decide) hinv

theorem tempActivityFactor_bounds {T : Rat} (hT : (25 : Rat) ≤ T) :
    (25 / 100) ≤ tempActivityFactor T ∧ tempActivityFactor T ≤ (1028 / 1000) := by
  dsimp [tempActivityFactor]
  by_cases hle : T ≤ 37
  · rw [if_pos hle]
    have h24 : (0 : Rat) ≤ 24 / 1000 := rat_div_nonneg (by decide) (by decide)
    have hlo_diff : (0 : Rat) ≤ (24 / 1000) * (T - 25) := Rat.mul_nonneg h24 (by grind)
    have hhi_diff : (24 / 1000) * (T - 25) ≤ (24 / 1000) * 12 :=
      Rat.mul_le_mul_of_nonneg_left (by grind) h24
    have hlo_cmp : (25 : Rat) / 100 ≤ 74 / 100 := by
      rw [Rat.div_def, Rat.div_def]
      exact Rat.mul_le_mul_of_nonneg_right (by decide) (Rat.le_of_lt (Rat.inv_pos.mpr (by decide)))
    have hhi_eq : (74 : Rat) / 100 + (24 / 1000) * 12 = 1028 / 1000 := by
      rw [Rat.div_def, Rat.div_def, Rat.div_def]
      have h100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
      have h1000 := Rat.mul_inv_cancel (1000 : Rat) (by decide)
      grind
    grind
  · rw [if_neg hle]
    have h35 : (0 : Rat) ≤ 35 / 1000 := rat_div_nonneg (by decide) (by decide)
    have hsub : 0 ≤ (35 / 1000) * (T - 37) := Rat.mul_nonneg h35 (by grind)
    have h102 : (102 : Rat) / 100 ≤ 1028 / 1000 := by
      rw [Rat.div_def, Rat.div_def]
      have h100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
      have h1000 := Rat.mul_inv_cancel (1000 : Rat) (by decide)
      have hpos : (0 : Rat) < (1000 : Rat)⁻¹ := Rat.inv_pos.mpr (by decide)
      have hle_num : (1020 : Rat) * (1000 : Rat)⁻¹ ≤ 1028 * (1000 : Rat)⁻¹ :=
        Rat.mul_le_mul_of_nonneg_right (by decide) (Rat.le_of_lt hpos)
      grind
    have h25_le : (25 : Rat) / 100 ≤ 1028 / 1000 := by
      rw [Rat.div_def, Rat.div_def]
      have h100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
      have h1000 := Rat.mul_inv_cancel (1000 : Rat) (by decide)
      have hpos : (0 : Rat) < (1000 : Rat)⁻¹ := Rat.inv_pos.mpr (by decide)
      have hle_num : (250 : Rat) * (1000 : Rat)⁻¹ ≤ 1028 * (1000 : Rat)⁻¹ :=
        Rat.mul_le_mul_of_nonneg_right (by decide) (Rat.le_of_lt hpos)
      grind
    rw [Rat.max_def]
    grind

private theorem ocv_cap_exact :
    (405 : Rat) / 100 * (1028 / 1000) * (115 / 100) = 478791 / 100000 := by
  rw [Rat.div_def, Rat.div_def, Rat.div_def, Rat.div_def]
  have h100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
  have h1000 := Rat.mul_inv_cancel (1000 : Rat) (by decide)
  have h100k := Rat.mul_inv_cancel (100000 : Rat) (by decide)
  grind

theorem stackOcv_bounds {cBlood cDiss tempC biofilm : Rat}
    (hcB : 0 ≤ cBlood) (hcD : 0 ≤ cDiss) (hT : (25 : Rat) ≤ tempC) (hbio : 0 ≤ biofilm) :
    0 ≤ stackOcv cBlood cDiss tempC biofilm ∧
      stackOcv cBlood cDiss tempC biofilm < (478791 / 100000) := by
  have h35 : (0 : Rat) ≤ 35 / 100 := rat_div_nonneg (by decide) (by decide)
  have htot : 0 ≤ totalCod cBlood cDiss := by
    dsimp [totalCod]
    have := Rat.mul_nonneg h35 hcD
    grind
  have hks : (0 : Rat) < 115 / 100 := rat_div_pos (by decide) (by decide)
  have hmon0 : 0 ≤ monod (totalCod cBlood cDiss) (115 / 100) := monod_nonneg htot hks
  have hmon1 : monod (totalCod cBlood cDiss) (115 / 100) < 1 := monod_lt_one htot hks
  have htemp := tempActivityFactor_bounds hT
  have h25pos : (0 : Rat) < 25 / 100 := rat_div_pos (by decide) (by decide)
  have htemp_pos : 0 < tempActivityFactor tempC := by grind
  have h115_nonneg : (0 : Rat) ≤ 115 / 100 := Rat.le_of_lt hks
  have hmin0 : 0 ≤ min (115 / 100) biofilm := by rw [Rat.min_def]; grind
  have hmin_le : min (115 / 100) biofilm ≤ 115 / 100 := by rw [Rat.min_def]; grind
  have h405_pos : (0 : Rat) < 405 / 100 := rat_div_pos (by decide) (by decide)
  have h0 : 0 ≤ stackOcv cBlood cDiss tempC biofilm := by
    dsimp [stackOcv]
    exact Rat.mul_nonneg (Rat.mul_nonneg (Rat.mul_nonneg (Rat.le_of_lt h405_pos) hmon0) (Rat.le_of_lt htemp_pos)) hmin0
  refine ⟨h0, ?_⟩
  by_cases hzero : min (115 / 100) biofilm = 0
  · dsimp [stackOcv]
    rw [hzero, Rat.mul_zero]
    exact rat_div_pos (by decide) (by decide)
  · have hmin_pos : 0 < min (115 / 100) biofilm := Rat.lt_of_le_of_ne hmin0 (Ne.symm hzero)
    have hcoeff_pos : 0 < (405 / 100) * tempActivityFactor tempC * min (115 / 100) biofilm :=
      Rat.mul_pos (Rat.mul_pos h405_pos htemp_pos) hmin_pos
    have hlt_step : stackOcv cBlood cDiss tempC biofilm <
        (405 / 100) * tempActivityFactor tempC * min (115 / 100) biofilm := by
      dsimp [stackOcv]
      have hmul : monod (totalCod cBlood cDiss) (115 / 100) *
          ((405 / 100) * tempActivityFactor tempC * min (115 / 100) biofilm) <
          1 * ((405 / 100) * tempActivityFactor tempC * min (115 / 100) biofilm) :=
        Rat.mul_lt_mul_of_pos_right hmon1 hcoeff_pos
      grind
    have htb_le : tempActivityFactor tempC * min (115 / 100) biofilm ≤ (1028 / 1000) * (115 / 100) := by
      have h1 : tempActivityFactor tempC * min (115 / 100) biofilm ≤
          tempActivityFactor tempC * (115 / 100) :=
        Rat.mul_le_mul_of_nonneg_left hmin_le (Rat.le_of_lt htemp_pos)
      have h2 : tempActivityFactor tempC * (115 / 100) ≤ (1028 / 1000) * (115 / 100) :=
        Rat.mul_le_mul_of_nonneg_right htemp.2 h115_nonneg
      grind
    have hfull_le : (405 / 100) * (tempActivityFactor tempC * min (115 / 100) biofilm) ≤
        (405 / 100) * ((1028 / 1000) * (115 / 100)) :=
      Rat.mul_le_mul_of_nonneg_left htb_le (Rat.le_of_lt h405_pos)
    have hcap := ocv_cap_exact
    grind

theorem stackOcv_step_bounds {cBlood cDiss tempC biofilmPrev cBloodPrev dt : Rat}
    (hcB : 0 ≤ cBlood) (hcD : 0 ≤ cDiss) (hT : (25 : Rat) ≤ tempC) :
    0 ≤ stackOcv cBlood cDiss tempC (nextBiofilm biofilmPrev cBloodPrev dt) ∧
      stackOcv cBlood cDiss tempC (nextBiofilm biofilmPrev cBloodPrev dt) < (478791 / 100000) := by
  have hb := nextBiofilm_bounds biofilmPrev cBloodPrev dt
  have h65 : (0 : Rat) ≤ 65 / 100 := rat_div_nonneg (by decide) (by decide)
  exact stackOcv_bounds hcB hcD hT (by grind)

theorem stackVoltage_bounds {cBlood cDiss tempC biofilm : Rat}
    (hcB : 0 ≤ cBlood) (hcD : 0 ≤ cDiss) (hT : (25 : Rat) ≤ tempC) (hbio : 0 ≤ biofilm) :
    0 ≤ stackVoltage cBlood cDiss tempC biofilm ∧
      stackVoltage cBlood cDiss tempC biofilm < (18672849 / 5000000) := by
  have hocv := stackOcv_bounds hcB hcD hT hbio
  have h78 : (0 : Rat) < 78 / 100 := rat_div_pos (by decide) (by decide)
  dsimp [stackVoltage]
  refine ⟨Rat.mul_nonneg hocv.1 (Rat.le_of_lt h78), ?_⟩
  have hlt : stackOcv cBlood cDiss tempC biofilm * (78 / 100) <
      (478791 / 100000) * (78 / 100) :=
    Rat.mul_lt_mul_of_pos_right hocv.2 h78
  have heq : (478791 : Rat) / 100000 * (78 / 100) = 18672849 / 5000000 := by
    rw [Rat.div_def, Rat.div_def, Rat.div_def]
    have h100k := Rat.mul_inv_cancel (100000 : Rat) (by decide)
    have h100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
    have h5m := Rat.mul_inv_cancel (5000000 : Rat) (by decide)
    grind
  grind

theorem stackPower_nonneg {vStack sigma : Rat} (hs : 0 ≤ sigma) :
    0 ≤ stackPower vStack sigma := by
  dsimp [stackPower]
  have hv2 : 0 ≤ vStack * vStack := by
    by_cases hv : 0 ≤ vStack
    · exact Rat.mul_nonneg hv hv
    · have hneg : 0 ≤ -vStack := by grind
      have := Rat.mul_nonneg hneg hneg
      grind
  have h24 : (0 : Rat) ≤ 24 / 10 := rat_div_nonneg (by decide) (by decide)
  have hq : 0 ≤ (vStack * vStack) / (24 / 10) := rat_div_nonneg hv2 h24
  have h68 : (0 : Rat) ≤ 68 / 100 := rat_div_nonneg (by decide) (by decide)
  have h3 : (0 : Rat) ≤ 3 / 100 := rat_div_nonneg (by decide) (by decide)
  have hcond : 0 ≤ (68 / 100) + (3 / 100) * sigma := by
    have := Rat.mul_nonneg h3 hs
    grind
  exact Rat.mul_nonneg hq hcond

end BioRobot.Electrochem

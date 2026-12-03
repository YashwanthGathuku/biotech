import BioRobot.Common

/-!
# T5: 4-Tier Energy Storage Conservation, Supercapacitor Envelope & 36% Elastic Tendon Reduction
(`ecobot_sim/physics.py:237, 246, 538-539, 552-566`)

Formalizes the 36% elastic tendon drive power reduction (`P_drive = (16/25) * P_raw`),
Tier 4 ATP supercapacitor energy (`[80, 2720]` mJ) and squared-voltage (`[32/100, 1088/100]` V^2,
certifying `0.56 < V_cap' < 3.30` V rationally), Tier 3 buffer SoC (`[0, 100]`%),
and exact energy conservation `(E_cap' - E_cap) + 25 * (SoC_buf' - SoC_buf) = dE`
across surplus, deficit-with-assist, and deficit-no-assist regimes.
-/

namespace BioRobot.Energy

open BioRobot.Common

def tendonReturnPct : Rat := 36

def rawDriveMw (motorActive : Bool) (linearVel : Rat) : Rat :=
  if motorActive && linearVel > (5 / 1000) then (185 / 100) else 0

def drivePower (pRaw : Rat) : Rat :=
  pRaw * (1 - tendonReturnPct / 100)

def capEnergyFromVsq (vSq : Rat) : Rat :=
  (1 / 2) * (1 / 2) * vSq * 1000

def capVoltageSq (eCap : Rat) : Rat :=
  (2 * eCap / 1000) / (1 / 2)

def tier3Assist (socBuf dt : Rat) : Rat :=
  min ((18 / 10) * dt) (socBuf * 2)

def nextCapEnergyUnclamped (eCap socBuf dE dt : Rat) : Rat :=
  if 0 ≤ dE then
    eCap + dE * (65 / 100)
  else
    let eMid := eCap + dE
    if eMid < 650 ∧ 5 < socBuf then
      eMid + tier3Assist socBuf dt
    else
      eMid

def nextCapEnergy (eCap socBuf dE dt : Rat) : Rat :=
  clamp (nextCapEnergyUnclamped eCap socBuf dE dt) 80 2720

def nextBufferSoc (eCap socBuf dE dt : Rat) : Rat :=
  if 0 ≤ dE then
    min 100 (socBuf + (dE * (35 / 100)) * (4 / 100))
  else if eCap + dE < 650 ∧ 5 < socBuf then
    max 0 (socBuf - tier3Assist socBuf dt * (4 / 100))
  else
    socBuf

theorem drivePower_eq (pRaw : Rat) :
    drivePower pRaw = (16 / 25) * pRaw := by
  dsimp [drivePower, tendonReturnPct]
  rw [Rat.div_def, Rat.div_def]
  have h100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
  have h25 := Rat.mul_inv_cancel (25 : Rat) (by decide)
  grind

theorem drivePower_le_raw {pRaw : Rat} (hp : 0 ≤ pRaw) :
    drivePower pRaw ≤ pRaw := by
  rw [drivePower_eq]
  have h16 : (16 : Rat) / 25 ≤ 1 := by
    rw [rat_div_le_iff (by decide)]; grind
  have := Rat.mul_le_mul_of_nonneg_right h16 hp
  grind

theorem drivePower_reduction_exact (pRaw : Rat) :
    pRaw - drivePower pRaw = (36 / 100) * pRaw := by
  dsimp [drivePower, tendonReturnPct]
  grind

theorem drivePower_active_value {v : Rat} (hv : (5 / 1000) < v) :
    drivePower (rawDriveMw true v) = 148 / 125 := by
  dsimp [rawDriveMw]
  have hb : (true && decide ((5 / 1000) < v)) = true := by
    simp [hv]
  rw [hb, if_pos rfl, drivePower_eq]
  rw [Rat.div_def, Rat.div_def, Rat.div_def]
  have h25 := Rat.mul_inv_cancel (25 : Rat) (by decide)
  have h100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
  have h125 := Rat.mul_inv_cancel (125 : Rat) (by decide)
  grind

theorem nextCapEnergy_bounds (eCap socBuf dE dt : Rat) :
    80 ≤ nextCapEnergy eCap socBuf dE dt ∧ nextCapEnergy eCap socBuf dE dt ≤ 2720 := by
  dsimp [nextCapEnergy]
  exact clamp_bounds _ 80 2720 (by decide)

theorem nextBufferSoc_bounds {eCap socBuf dE dt : Rat}
    (hs0 : 0 ≤ socBuf) (hs1 : socBuf ≤ 100) (hdt : 0 ≤ dt) :
    0 ≤ nextBufferSoc eCap socBuf dE dt ∧ nextBufferSoc eCap socBuf dE dt ≤ 100 := by
  dsimp [nextBufferSoc]
  by_cases hdE : 0 ≤ dE
  · rw [if_pos hdE]
    have h35 : (0 : Rat) ≤ 35 / 100 := rat_div_nonneg (by decide) (by decide)
    have h4 : (0 : Rat) ≤ 4 / 100 := rat_div_nonneg (by decide) (by decide)
    have hgain : 0 ≤ (dE * (35 / 100)) * (4 / 100) :=
      Rat.mul_nonneg (Rat.mul_nonneg hdE h35) h4
    rw [Rat.min_def]
    grind
  · rw [if_neg hdE]
    by_cases hassist : eCap + dE < 650 ∧ 5 < socBuf
    · rw [if_pos hassist]
      have h18 : (0 : Rat) ≤ 18 / 10 := rat_div_nonneg (by decide) (by decide)
      have ha_nonneg : 0 ≤ tier3Assist socBuf dt := by
        dsimp [tier3Assist]
        have h1 : 0 ≤ (18 / 10) * dt := Rat.mul_nonneg h18 hdt
        rw [Rat.min_def]
        grind
      have h4 : (0 : Rat) ≤ 4 / 100 := rat_div_nonneg (by decide) (by decide)
      have hdrop : 0 ≤ tier3Assist socBuf dt * (4 / 100) := Rat.mul_nonneg ha_nonneg h4
      rw [Rat.max_def]
      grind
    · rw [if_neg hassist]
      exact ⟨hs0, hs1⟩

theorem capVoltageSq_eq (eCap : Rat) :
    capVoltageSq eCap = eCap / 250 := by
  dsimp [capVoltageSq]
  rw [Rat.div_def, Rat.div_def, Rat.div_def, Rat.div_def]
  have h1000 := Rat.mul_inv_cancel (1000 : Rat) (by decide)
  have h2 := Rat.mul_inv_cancel (2 : Rat) (by decide)
  have h250 := Rat.mul_inv_cancel (250 : Rat) (by decide)
  have hhalf_ne : (1 : Rat) * (2 : Rat)⁻¹ ≠ 0 := by
    have := Rat.inv_pos.mpr (show (0 : Rat) < 2 by decide)
    grind
  have hinv_half := Rat.mul_inv_cancel _ hhalf_ne
  grind

theorem capVoltageSq_inv (vSq eCap : Rat) :
    capVoltageSq (capEnergyFromVsq vSq) = vSq ∧
      capEnergyFromVsq (capVoltageSq eCap) = eCap := by
  rw [capVoltageSq_eq, capVoltageSq_eq]
  dsimp [capEnergyFromVsq]
  rw [Rat.div_def, Rat.div_def, Rat.div_def]
  have h2 := Rat.mul_inv_cancel (2 : Rat) (by decide)
  have h250 := Rat.mul_inv_cancel (250 : Rat) (by decide)
  grind

theorem capVoltageSq_bounds {eCap' : Rat} (hlo : 80 ≤ eCap') (hhi : eCap' ≤ 2720) :
    (32 / 100) ≤ capVoltageSq eCap' ∧ capVoltageSq eCap' ≤ (1088 / 100) := by
  rw [capVoltageSq_eq]
  refine ⟨?_, ?_⟩
  · rw [rat_le_div_iff (by decide)]
    rw [Rat.div_def]
    have h100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
    have hpos : (0 : Rat) < (100 : Rat)⁻¹ := Rat.inv_pos.mpr (by decide)
    have hle : (32 : Rat) * 250 * (100 : Rat)⁻¹ ≤ 80 := by
      have : (32 : Rat) * 250 = 8000 := by grind
      grind
    grind
  · rw [rat_div_le_iff (by decide)]
    rw [Rat.div_def]
    have h100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
    have heq : (1088 : Rat) * (100 : Rat)⁻¹ * 250 = 2720 := by grind
    grind

theorem capVoltage_envelope_sq (eCap socBuf dE dt : Rat) :
    (56 / 100) * (56 / 100) < capVoltageSq (nextCapEnergy eCap socBuf dE dt) ∧
      capVoltageSq (nextCapEnergy eCap socBuf dE dt) < (330 / 100) * (330 / 100) := by
  have hb := nextCapEnergy_bounds eCap socBuf dE dt
  have hv := capVoltageSq_bounds hb.1 hb.2
  have hlo : (56 : Rat) / 100 * (56 / 100) < 32 / 100 := by
    rw [Rat.div_def, Rat.div_def]
    have hpos : (0 : Rat) < (100 : Rat)⁻¹ := Rat.inv_pos.mpr (by decide)
    have h100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
    have hsq : (56 : Rat) * 56 < 3200 := by grind
    have hmul : (56 : Rat) * 56 * ((100 : Rat)⁻¹ * (100 : Rat)⁻¹) <
        3200 * ((100 : Rat)⁻¹ * (100 : Rat)⁻¹) :=
      Rat.mul_lt_mul_of_pos_right hsq (Rat.mul_pos hpos hpos)
    grind
  have hhi : (1088 : Rat) / 100 < (330 / 100) * (330 / 100) := by
    rw [Rat.div_def, Rat.div_def]
    have hpos : (0 : Rat) < (100 : Rat)⁻¹ := Rat.inv_pos.mpr (by decide)
    have h100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
    have hsq : (108800 : Rat) < 330 * 330 := by grind
    have hmul : (108800 : Rat) * ((100 : Rat)⁻¹ * (100 : Rat)⁻¹) <
        330 * 330 * ((100 : Rat)⁻¹ * (100 : Rat)⁻¹) :=
      Rat.mul_lt_mul_of_pos_right hsq (Rat.mul_pos hpos hpos)
    grind
  grind

theorem energy_conservation_surplus {eCap socBuf dE dt : Rat}
    (hdE : 0 ≤ dE)
    (hlo : 80 ≤ eCap + dE * (65 / 100))
    (hhi : eCap + dE * (65 / 100) ≤ 2720)
    (hsoc : socBuf + (dE * (35 / 100)) * (4 / 100) ≤ 100) :
    (nextCapEnergy eCap socBuf dE dt - eCap) +
      25 * (nextBufferSoc eCap socBuf dE dt - socBuf) = dE := by
  have hcap : nextCapEnergy eCap socBuf dE dt = eCap + dE * (65 / 100) := by
    dsimp [nextCapEnergy, nextCapEnergyUnclamped, clamp]
    rw [if_pos hdE, Rat.max_def, Rat.min_def]
    grind
  have hbuf : nextBufferSoc eCap socBuf dE dt = socBuf + (dE * (35 / 100)) * (4 / 100) := by
    dsimp [nextBufferSoc]
    rw [if_pos hdE, Rat.min_def]
    grind
  rw [hcap, hbuf, Rat.div_def, Rat.div_def, Rat.div_def]
  have h100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
  grind

theorem energy_conservation_deficit_assist {eCap socBuf dE dt : Rat}
    (hdE : dE < 0) (heMid : eCap + dE < 650) (hs5 : 5 < socBuf)
    (hdt : 0 ≤ dt) (hlo : 80 ≤ eCap + dE + tier3Assist socBuf dt) (hs100 : socBuf ≤ 100) :
    (nextCapEnergy eCap socBuf dE dt - eCap) +
      25 * (nextBufferSoc eCap socBuf dE dt - socBuf) = dE := by
  have ha_le : tier3Assist socBuf dt ≤ socBuf * 2 := by
    dsimp [tier3Assist]; rw [Rat.min_def]; grind
  have h18 : (0 : Rat) ≤ 18 / 10 := rat_div_nonneg (by decide) (by decide)
  have ha_nonneg : 0 ≤ tier3Assist socBuf dt := by
    dsimp [tier3Assist]
    have := Rat.mul_nonneg h18 hdt
    rw [Rat.min_def]; grind
  have hhi : eCap + dE + tier3Assist socBuf dt ≤ 2720 := by grind
  have h4 : (0 : Rat) ≤ 4 / 100 := rat_div_nonneg (by decide) (by decide)
  have hsoc_nonneg : 0 ≤ socBuf - tier3Assist socBuf dt * (4 / 100) := by
    have h1 : tier3Assist socBuf dt * (4 / 100) ≤ (socBuf * 2) * (4 / 100) :=
      Rat.mul_le_mul_of_nonneg_right ha_le h4
    have h2 : (socBuf * 2) * (4 / 100) ≤ socBuf := by
      rw [Rat.div_def]
      have h100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
      have hinv : (0 : Rat) ≤ (100 : Rat)⁻¹ := Rat.le_of_lt (Rat.inv_pos.mpr (by decide))
      have hmul : (8 : Rat) * (100 : Rat)⁻¹ ≤ 100 * (100 : Rat)⁻¹ :=
        Rat.mul_le_mul_of_nonneg_right (by decide) hinv
      have hmul2 : socBuf * ((8 : Rat) * (100 : Rat)⁻¹) ≤ socBuf * 1 :=
        Rat.mul_le_mul_of_nonneg_left (by grind) (by grind)
      grind
    grind
  have hnot : ¬ (0 ≤ dE) := by grind
  have hcap : nextCapEnergy eCap socBuf dE dt = eCap + dE + tier3Assist socBuf dt := by
    dsimp [nextCapEnergy, nextCapEnergyUnclamped, clamp]
    rw [if_neg hnot, if_pos ⟨heMid, hs5⟩, Rat.max_def, Rat.min_def]
    grind
  have hbuf : nextBufferSoc eCap socBuf dE dt = socBuf - tier3Assist socBuf dt * (4 / 100) := by
    dsimp [nextBufferSoc]
    rw [if_neg hnot, if_pos ⟨heMid, hs5⟩, Rat.max_def]
    grind
  rw [hcap, hbuf, Rat.div_def]
  have h100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
  grind

theorem energy_conservation_deficit_no_assist {eCap socBuf dE dt : Rat}
    (hdE : dE < 0) (hno : ¬ (eCap + dE < 650 ∧ 5 < socBuf))
    (hlo : 80 ≤ eCap + dE) (heCap : eCap ≤ 2720) :
    (nextCapEnergy eCap socBuf dE dt - eCap) +
      25 * (nextBufferSoc eCap socBuf dE dt - socBuf) = dE := by
  have hnot : ¬ (0 ≤ dE) := by grind
  have hcap : nextCapEnergy eCap socBuf dE dt = eCap + dE := by
    dsimp [nextCapEnergy, nextCapEnergyUnclamped, clamp]
    rw [if_neg hnot, if_neg hno, Rat.max_def, Rat.min_def]
    grind
  have hbuf : nextBufferSoc eCap socBuf dE dt = socBuf := by
    dsimp [nextBufferSoc]
    rw [if_neg hnot, if_neg hno]
  rw [hcap, hbuf]
  grind

theorem energy_conservation_unsaturated {eCap socBuf dE dt : Rat}
    (heHi : eCap ≤ 2720) (hsHi : socBuf ≤ 100) (hdt : 0 ≤ dt)
    (hlo : 80 ≤ nextCapEnergyUnclamped eCap socBuf dE dt)
    (hhi : nextCapEnergyUnclamped eCap socBuf dE dt ≤ 2720)
    (hsuf : 0 ≤ dE → socBuf + (dE * (35 / 100)) * (4 / 100) ≤ 100) :
    (nextCapEnergy eCap socBuf dE dt - eCap) +
      25 * (nextBufferSoc eCap socBuf dE dt - socBuf) = dE := by
  by_cases hdE : 0 ≤ dE
  · have hlo' : 80 ≤ eCap + dE * (65 / 100) := by
      dsimp [nextCapEnergyUnclamped] at hlo; rw [if_pos hdE] at hlo; exact hlo
    have hhi' : eCap + dE * (65 / 100) ≤ 2720 := by
      dsimp [nextCapEnergyUnclamped] at hhi; rw [if_pos hdE] at hhi; exact hhi
    exact energy_conservation_surplus hdE hlo' hhi' (hsuf hdE)
  · have hdElt : dE < 0 := by grind
    by_cases hassist : eCap + dE < 650 ∧ 5 < socBuf
    · have hlo' : 80 ≤ eCap + dE + tier3Assist socBuf dt := by
        dsimp [nextCapEnergyUnclamped] at hlo
        rw [if_neg hdE, if_pos hassist] at hlo
        exact hlo
      exact energy_conservation_deficit_assist hdElt hassist.1 hassist.2 hdt hlo' hsHi
    · have hlo' : 80 ≤ eCap + dE := by
        dsimp [nextCapEnergyUnclamped] at hlo
        rw [if_neg hdE, if_neg hassist] at hlo
        exact hlo
      exact energy_conservation_deficit_no_assist hdElt hassist hlo' heHi

end BioRobot.Energy

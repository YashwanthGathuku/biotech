import BioRobot.Common

/-!
# T3: Gastric Hydrolysis & Intestinal COD Conservation (`ecobot_sim/physics.py:478-493`)

Formalizes circulatory mixing factor bounds (`[0.80, 1.35]`), non-negativity of
hydrolyzed/particulate/dissolved/blood COD and intestinal absorption flux,
exact intestinal membrane mass conservation under `0 ≤ exchangeAlpha ≤ 1`,
guarantee via `dt ≤ 296/100 ∧ mix ≤ 27/20`, and total digestible COD balance.
-/

namespace BioRobot.Digestion

open BioRobot.Common

def pumpMlS (pumpRate : Rat) : Rat :=
  (pumpRate / 1000) / 60

def mixingFactor (pumpRate : Rat) : Rat :=
  (80 / 100) + (55 / 100) * min 1 (pumpMlS pumpRate / (8 / 1000))

def hydrolyzedCod (cPart kHydro mix dt : Rat) : Rat :=
  min cPart (cPart * kHydro * mix * dt)

def cPartMid (cPart kHydro mix dt : Rat) : Rat :=
  cPart - hydrolyzedCod cPart kHydro mix dt

def cDissMid (cDiss fInd hydro : Rat) : Rat :=
  cDiss + hydro * (1 - fInd * (25 / 100))

def exchangeAlpha (mix dt : Rat) : Rat :=
  (25 / 100) * mix * dt

def transferCod (cDissM cBlood mix dt : Rat) : Rat :=
  (cDissM - cBlood) * exchangeAlpha mix dt

def cDissNext (cDissM cBlood mix dt : Rat) : Rat :=
  max 0 (cDissM - transferCod cDissM cBlood mix dt)

def cBloodNext (cDissM cBlood mix dt : Rat) : Rat :=
  max 0 (cBlood + transferCod cDissM cBlood mix dt)

def intestineFluxMgS (cDissM cBlood mix dt vRes : Rat) : Rat :=
  max 0 (transferCod cDissM cBlood mix dt / max dt (1 / 10000)) * (vRes / 1000) * 1000

theorem mixingFactor_bounds {pumpRate : Rat} (hp : 0 ≤ pumpRate) :
    (80 / 100) ≤ mixingFactor pumpRate ∧ mixingFactor pumpRate ≤ (135 / 100) := by
  dsimp [mixingFactor, pumpMlS]
  have h1000 : (0 : Rat) ≤ 1000 := by decide
  have h60 : (0 : Rat) ≤ 60 := by decide
  have hp1 : 0 ≤ (pumpRate / 1000) / 60 :=
    rat_div_nonneg (rat_div_nonneg hp h1000) h60
  have h8 : (0 : Rat) < 8 / 1000 := rat_div_pos (by decide) (by decide)
  have hratio : 0 ≤ (pumpRate / 1000) / 60 / (8 / 1000) :=
    rat_div_nonneg hp1 (Rat.le_of_lt h8)
  have hmin_ge0 : 0 ≤ min 1 ((pumpRate / 1000) / 60 / (8 / 1000)) := by
    rw [Rat.min_def]; grind
  have hmin_le1 : min 1 ((pumpRate / 1000) / 60 / (8 / 1000)) ≤ 1 := by
    rw [Rat.min_def]; grind
  have h55_nonneg : (0 : Rat) ≤ 55 / 100 := rat_div_nonneg (by decide) (by decide)
  have hmul1 : 0 ≤ (55 / 100) * min 1 ((pumpRate / 1000) / 60 / (8 / 1000)) :=
    Rat.mul_nonneg h55_nonneg hmin_ge0
  have hmul2 : (55 / 100) * min 1 ((pumpRate / 1000) / 60 / (8 / 1000)) ≤ (55 / 100) * 1 :=
    Rat.mul_le_mul_of_nonneg_left hmin_le1 h55_nonneg
  have hsum : (80 : Rat) / 100 + 55 / 100 = 135 / 100 := by
    rw [Rat.div_def, Rat.div_def, Rat.div_def]
    grind
  grind

theorem hydrolyzedCod_bounds {cPart kHydro mix dt : Rat}
    (hc : 0 ≤ cPart) (hk : 0 ≤ kHydro) (hm : 0 ≤ mix) (hdt : 0 ≤ dt) :
    0 ≤ hydrolyzedCod cPart kHydro mix dt ∧ hydrolyzedCod cPart kHydro mix dt ≤ cPart := by
  dsimp [hydrolyzedCod]
  have hprod : 0 ≤ cPart * kHydro * mix * dt :=
    Rat.mul_nonneg (Rat.mul_nonneg (Rat.mul_nonneg hc hk) hm) hdt
  rw [Rat.min_def]
  grind

theorem cPartMid_nonneg (cPart kHydro mix dt : Rat) :
    0 ≤ cPartMid cPart kHydro mix dt := by
  dsimp [cPartMid, hydrolyzedCod]
  rw [Rat.min_def]
  grind

theorem cDissMid_nonneg {cDiss fInd hydro : Rat}
    (hc : 0 ≤ cDiss) (hh : 0 ≤ hydro) (hf : fInd ≤ 1) :
    0 ≤ cDissMid cDiss fInd hydro := by
  dsimp [cDissMid]
  have h25 : (0 : Rat) ≤ 25 / 100 := rat_div_nonneg (by decide) (by decide)
  have h25_le : fInd * (25 / 100) ≤ 1 * (25 / 100) :=
    Rat.mul_le_mul_of_nonneg_right hf h25
  have h25_le1 : (25 : Rat) / 100 ≤ 1 := by
    rw [rat_div_le_iff (by decide)]; grind
  have hfac : 0 ≤ 1 - fInd * (25 / 100) := by grind
  have hmul : 0 ≤ hydro * (1 - fInd * (25 / 100)) := Rat.mul_nonneg hh hfac
  grind

theorem cDissNext_nonneg (cDissM cBlood mix dt : Rat) :
    0 ≤ cDissNext cDissM cBlood mix dt := by
  dsimp [cDissNext]
  rw [Rat.max_def]
  grind

theorem cBloodNext_nonneg (cDissM cBlood mix dt : Rat) :
    0 ≤ cBloodNext cDissM cBlood mix dt := by
  dsimp [cBloodNext]
  rw [Rat.max_def]
  grind

theorem intestineFluxMgS_nonneg {cDissM cBlood mix dt vRes : Rat} (hv : 0 ≤ vRes) :
    0 ≤ intestineFluxMgS cDissM cBlood mix dt vRes := by
  dsimp [intestineFluxMgS]
  have hmax : 0 ≤ max 0 (transferCod cDissM cBlood mix dt / max dt (1 / 10000)) := by
    rw [Rat.max_def]; grind
  have hvol : 0 ≤ vRes / 1000 := rat_div_nonneg hv (by decide)
  exact Rat.mul_nonneg (Rat.mul_nonneg hmax hvol) (by decide)

theorem exchangeAlpha_bounds {mix dt : Rat}
    (hm0 : 0 ≤ mix) (hm1 : mix ≤ 27 / 20) (hdt0 : 0 ≤ dt) (hdt1 : dt ≤ 296 / 100) :
    0 ≤ exchangeAlpha mix dt ∧ exchangeAlpha mix dt ≤ 1 := by
  dsimp [exchangeAlpha]
  have h25 : (0 : Rat) ≤ 25 / 100 := rat_div_nonneg (by decide) (by decide)
  have ha0 : 0 ≤ (25 / 100) * mix * dt :=
    Rat.mul_nonneg (Rat.mul_nonneg h25 hm0) hdt0
  have hprod1 : (25 / 100) * mix ≤ (25 / 100) * (27 / 20) :=
    Rat.mul_le_mul_of_nonneg_left hm1 h25
  have hm_prod_nonneg : 0 ≤ (25 / 100) * mix := Rat.mul_nonneg h25 hm0
  have hprod2 : (25 / 100) * mix * dt ≤ (25 / 100) * mix * (296 / 100) :=
    Rat.mul_le_mul_of_nonneg_left hdt1 hm_prod_nonneg
  have h296 : (0 : Rat) ≤ 296 / 100 := rat_div_nonneg (by decide) (by decide)
  have hprod3 : (25 / 100) * mix * (296 / 100) ≤ (25 / 100) * (27 / 20) * (296 / 100) :=
    Rat.mul_le_mul_of_nonneg_right hprod1 h296
  have hbound : ((25 : Rat) / 100) * (27 / 20) * (296 / 100) ≤ 1 := by
    rw [Rat.div_def, Rat.div_def, Rat.div_def]
    have hinv100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
    have hinv20 := Rat.mul_inv_cancel (20 : Rat) (by decide)
    have hpos100 : (0 : Rat) < (100 : Rat)⁻¹ := Rat.inv_pos.mpr (by decide)
    have hpos20 : (0 : Rat) < (20 : Rat)⁻¹ := Rat.inv_pos.mpr (by decide)
    have hpos_den : (0 : Rat) < (100 : Rat)⁻¹ * (20 : Rat)⁻¹ * (100 : Rat)⁻¹ :=
      Rat.mul_pos (Rat.mul_pos hpos100 hpos20) hpos100
    have h999 : (25 : Rat) * 27 * 296 = 199800 := by grind
    have h200k : (100 : Rat) * 20 * 100 = 200000 := by grind
    have hmul_le : (199800 : Rat) * ((100 : Rat)⁻¹ * (20 : Rat)⁻¹ * (100 : Rat)⁻¹) ≤
        200000 * ((100 : Rat)⁻¹ * (20 : Rat)⁻¹ * (100 : Rat)⁻¹) :=
      Rat.mul_le_mul_of_nonneg_right (by decide) (Rat.le_of_lt hpos_den)
    grind
  grind

theorem membrane_conservation {cDissM cBlood mix dt : Rat}
    (hd : 0 ≤ cDissM) (hb : 0 ≤ cBlood)
    (ha0 : 0 ≤ exchangeAlpha mix dt) (ha1 : exchangeAlpha mix dt ≤ 1) :
    cDissNext cDissM cBlood mix dt + cBloodNext cDissM cBlood mix dt = cDissM + cBlood := by
  have hdiss_eq : cDissM - transferCod cDissM cBlood mix dt =
      cDissM * (1 - exchangeAlpha mix dt) + cBlood * exchangeAlpha mix dt := by
    dsimp [transferCod]; grind
  have hblood_eq : cBlood + transferCod cDissM cBlood mix dt =
      cBlood * (1 - exchangeAlpha mix dt) + cDissM * exchangeAlpha mix dt := by
    dsimp [transferCod]; grind
  have hd_nonneg : 0 ≤ cDissM - transferCod cDissM cBlood mix dt := by
    rw [hdiss_eq]
    have h1 : 0 ≤ cDissM * (1 - exchangeAlpha mix dt) :=
      Rat.mul_nonneg hd ((Rat.le_iff_sub_nonneg _ _).mp ha1)
    have h2 : 0 ≤ cBlood * exchangeAlpha mix dt := Rat.mul_nonneg hb ha0
    grind
  have hb_nonneg : 0 ≤ cBlood + transferCod cDissM cBlood mix dt := by
    rw [hblood_eq]
    have h1 : 0 ≤ cBlood * (1 - exchangeAlpha mix dt) :=
      Rat.mul_nonneg hb ((Rat.le_iff_sub_nonneg _ _).mp ha1)
    have h2 : 0 ≤ cDissM * exchangeAlpha mix dt := Rat.mul_nonneg hd ha0
    grind
  dsimp [cDissNext, cBloodNext]
  rw [Rat.max_def, Rat.max_def]
  grind

theorem total_digestible_cod_balance {cPart cDiss cBlood kHydro fInd mix dt : Rat}
    (hd : 0 ≤ cDiss) (hb : 0 ≤ cBlood) (hc : 0 ≤ cPart) (hk : 0 ≤ kHydro)
    (hf : fInd ≤ 1)
    (hm0 : 0 ≤ mix) (hm1 : mix ≤ 27 / 20) (hdt0 : 0 ≤ dt) (hdt1 : dt ≤ 296 / 100) :
    cPartMid cPart kHydro mix dt +
      cDissNext (cDissMid cDiss fInd (hydrolyzedCod cPart kHydro mix dt)) cBlood mix dt +
      cBloodNext (cDissMid cDiss fInd (hydrolyzedCod cPart kHydro mix dt)) cBlood mix dt =
    cPart + cDiss + cBlood - (25 / 100) * fInd * hydrolyzedCod cPart kHydro mix dt := by
  have hh := hydrolyzedCod_bounds hc hk hm0 hdt0
  have hdM := cDissMid_nonneg hd hh.1 hf
  have ha := exchangeAlpha_bounds hm0 hm1 hdt0 hdt1
  have hcons := membrane_conservation hdM hb ha.1 ha.2
  dsimp [cPartMid, cDissMid] at *
  grind

end BioRobot.Digestion

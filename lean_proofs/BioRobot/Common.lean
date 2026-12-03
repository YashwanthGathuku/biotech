/-!
# Shared Rational (`Rat`) Arithmetic & Clamping Helpers

Offline Lean 4.33.1 helpers built strictly on `Init.Data.Rat` (zero Mathlib, zero `Float`).
-/

namespace BioRobot.Common

theorem rat_div_le_iff {a b c : Rat} (hb : 0 < b) : a / b ≤ c ↔ a ≤ c * b := by
  rw [← Rat.not_lt, ← Rat.not_lt, Rat.lt_div_iff hb, Rat.mul_comm]

theorem rat_le_div_iff {a b c : Rat} (hc : 0 < c) : a ≤ b / c ↔ a * c ≤ b := by
  rw [← Rat.not_lt, ← Rat.not_lt, Rat.div_lt_iff hc]

theorem rat_div_nonneg {a b : Rat} (ha : 0 ≤ a) (hb : 0 ≤ b) : 0 ≤ a / b := by
  by_cases h : b = 0
  · subst h
    rw [Rat.div_def, Rat.inv_zero, Rat.mul_zero]
    exact Rat.le_refl
  · have hb_pos : 0 < b := Rat.lt_of_le_of_ne hb (Ne.symm h)
    rw [Rat.div_def]
    exact Rat.mul_nonneg ha (Rat.le_of_lt (Rat.inv_pos.mpr hb_pos))

theorem rat_div_pos {a b : Rat} (ha : 0 < a) (hb : 0 < b) : 0 < a / b := by
  rw [Rat.div_def]
  exact Rat.mul_pos ha (Rat.inv_pos.mpr hb)

def clamp (x lo hi : Rat) : Rat := max lo (min hi x)

theorem clamp_bounds (x lo hi : Rat) (h : lo ≤ hi) :
    lo ≤ clamp x lo hi ∧ clamp x lo hi ≤ hi := by
  dsimp [clamp]
  rw [Rat.max_def, Rat.min_def]
  grind

theorem convex_combo_bounds {cur feed alpha lo hi : Rat}
    (ha0 : 0 ≤ alpha) (ha1 : alpha ≤ 1)
    (hcur : lo ≤ cur ∧ cur ≤ hi) (hfeed : lo ≤ feed ∧ feed ≤ hi) :
    lo ≤ cur * (1 - alpha) + feed * alpha ∧ cur * (1 - alpha) + feed * alpha ≤ hi := by
  have h1 : 0 ≤ (1 - alpha) * (cur - lo) :=
    Rat.mul_nonneg ((Rat.le_iff_sub_nonneg _ _).mp ha1) ((Rat.le_iff_sub_nonneg _ _).mp hcur.1)
  have h2 : 0 ≤ alpha * (feed - lo) :=
    Rat.mul_nonneg ha0 ((Rat.le_iff_sub_nonneg _ _).mp hfeed.1)
  have h3 : 0 ≤ (1 - alpha) * (hi - cur) :=
    Rat.mul_nonneg ((Rat.le_iff_sub_nonneg _ _).mp ha1) ((Rat.le_iff_sub_nonneg _ _).mp hcur.2)
  have h4 : 0 ≤ alpha * (hi - feed) :=
    Rat.mul_nonneg ha0 ((Rat.le_iff_sub_nonneg _ _).mp hfeed.2)
  grind

theorem convex_diff_bounds {cur target alpha lo hi : Rat}
    (ha0 : 0 ≤ alpha) (ha1 : alpha ≤ 1)
    (hcur : lo ≤ cur ∧ cur ≤ hi) (htarget : lo ≤ target ∧ target ≤ hi) :
    lo ≤ cur + (target - cur) * alpha ∧ cur + (target - cur) * alpha ≤ hi := by
  have hEq : cur + (target - cur) * alpha = cur * (1 - alpha) + target * alpha := by grind
  rw [hEq]
  exact convex_combo_bounds ha0 ha1 hcur htarget

end BioRobot.Common

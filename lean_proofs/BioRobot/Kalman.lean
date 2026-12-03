import BioRobot.Common

/-!
# T1: 1D Kalman Filter (`ecobot_sim/physics.py:110-124`)

Formalizes `KalmanFilter1D` covariance bounds, Kalman gain bounds, convex-hull
estimator invariance, algebraic Riccati fixed-point identity, two-sided monotone
contraction toward `P*`, and concrete `q = 1/100, r = 1/10` verification.
-/

namespace BioRobot.Kalman

open BioRobot.Common

def defaultQ : Rat := 1 / 100
def defaultR : Rat := 1 / 10
def defaultP0 : Rat := 1
def defaultX0 : Rat := 24

def kalmanPPre (p q : Rat) : Rat := p + q

def kalmanGain (p q r : Rat) : Rat :=
  kalmanPPre p q / (kalmanPPre p q + r)

def kalmanXNext (x z p q r : Rat) : Rat :=
  x + kalmanGain p q r * (z - x)

def kalmanPNext (p q r : Rat) : Rat :=
  kalmanPPre p q * (1 - kalmanGain p q r)

theorem kalmanPNext_eq_rational (p q r : Rat) (hne : kalmanPPre p q + r ≠ 0) :
    kalmanPNext p q r = r * kalmanPPre p q / (kalmanPPre p q + r) := by
  dsimp [kalmanPNext, kalmanGain, kalmanPPre] at *
  rw [Rat.div_def]
  have hinv := Rat.mul_inv_cancel _ hne
  grind

theorem kalmanGain_bounds {p q r : Rat} (hp : 0 < p) (hq : 0 < q) (hr : 0 < r) :
    0 < kalmanGain p q r ∧ kalmanGain p q r < 1 := by
  dsimp [kalmanGain, kalmanPPre]
  have hnum : 0 < p + q := by grind
  have hden : 0 < p + q + r := by grind
  refine ⟨rat_div_pos hnum hden, ?_⟩
  rw [Rat.div_lt_iff hden]
  grind

theorem kalmanGain_bounds_nonneg {p q r : Rat} (hp : 0 ≤ p) (hq : 0 ≤ q) (hr : 0 < r) :
    0 ≤ kalmanGain p q r ∧ kalmanGain p q r < 1 := by
  dsimp [kalmanGain, kalmanPPre]
  have hnum : 0 ≤ p + q := by grind
  have hden : 0 < p + q + r := by grind
  refine ⟨rat_div_nonneg hnum (Rat.le_of_lt hden), ?_⟩
  rw [Rat.div_lt_iff hden]
  grind

theorem kalmanPNext_bounds {p q r : Rat} (hp : 0 < p) (hq : 0 < q) (hr : 0 < r) :
    0 < kalmanPNext p q r ∧ kalmanPNext p q r < r := by
  have hden_pos : 0 < kalmanPPre p q + r := by
    dsimp [kalmanPPre]; grind
  have hne : kalmanPPre p q + r ≠ 0 := by grind
  rw [kalmanPNext_eq_rational p q r hne]
  have hpre : 0 < kalmanPPre p q := by
    dsimp [kalmanPPre]; grind
  have hnum : 0 < r * kalmanPPre p q := Rat.mul_pos hr hpre
  refine ⟨rat_div_pos hnum hden_pos, ?_⟩
  rw [Rat.div_lt_iff hden_pos]
  have hlt : kalmanPPre p q < kalmanPPre p q + r := by grind
  exact Rat.mul_lt_mul_of_pos_left hlt hr

theorem kalmanPNext_bounds_nonneg {p q r : Rat} (hp : 0 ≤ p) (hq : 0 ≤ q) (hr : 0 < r) :
    0 ≤ kalmanPNext p q r ∧ kalmanPNext p q r < r := by
  have hden_pos : 0 < kalmanPPre p q + r := by
    dsimp [kalmanPPre]; grind
  have hne : kalmanPPre p q + r ≠ 0 := by grind
  rw [kalmanPNext_eq_rational p q r hne]
  have hpre : 0 ≤ kalmanPPre p q := by
    dsimp [kalmanPPre]; grind
  have hnum : 0 ≤ r * kalmanPPre p q := Rat.mul_nonneg (Rat.le_of_lt hr) hpre
  refine ⟨rat_div_nonneg hnum (Rat.le_of_lt hden_pos), ?_⟩
  rw [Rat.div_lt_iff hden_pos]
  have hlt : kalmanPPre p q < kalmanPPre p q + r := by grind
  exact Rat.mul_lt_mul_of_pos_left hlt hr

theorem kalmanXNext_convex_hull {x z p q r a b : Rat}
    (hp : 0 ≤ p) (hq : 0 ≤ q) (hr : 0 < r)
    (hax : a ≤ x) (hxb : x ≤ b) (haz : a ≤ z) (hzb : z ≤ b) :
    a ≤ kalmanXNext x z p q r ∧ kalmanXNext x z p q r ≤ b := by
  have hk := kalmanGain_bounds_nonneg hp hq hr
  have hk0 : 0 ≤ kalmanGain p q r := hk.1
  have hk1 : kalmanGain p q r ≤ 1 := Rat.le_of_lt hk.2
  dsimp [kalmanXNext]
  rw [Rat.mul_comm (kalmanGain p q r) (z - x)]
  exact convex_diff_bounds hk0 hk1 ⟨hax, hxb⟩ ⟨haz, hzb⟩

private theorem riccati_pStar_lt_r {q r pStar : Rat}
    (hq : 0 < q) (hr : 0 < r) (hpStar : 0 ≤ pStar)
    (hfp : pStar * pStar + q * pStar = q * r) :
    pStar < r := by
  by_cases hp0 : pStar = 0
  · subst hp0; exact hr
  · have hp_pos : 0 < pStar := Rat.lt_of_le_of_ne hpStar (Ne.symm hp0)
    have hsq : 0 < pStar * pStar := Rat.mul_pos hp_pos hp_pos
    have hq_diff : 0 < q * (r - pStar) := by grind
    by_cases hle : r ≤ pStar
    · have hnonpos : q * (r - pStar) ≤ 0 := by
        have hsub : r - pStar ≤ 0 := by grind
        have : 0 ≤ q * (pStar - r) := Rat.mul_nonneg (Rat.le_of_lt hq) (by grind)
        grind
      grind
    · grind

theorem kalman_riccati_fixed_point {q r pStar : Rat}
    (hq : 0 < q) (hr : 0 < r) (hpStar : 0 ≤ pStar)
    (hfp : pStar * pStar + q * pStar = q * r) :
    kalmanPNext pStar q r = pStar := by
  have hden_pos : 0 < kalmanPPre pStar q + r := by
    dsimp [kalmanPPre]; grind
  have hne : kalmanPPre pStar q + r ≠ 0 := by grind
  rw [kalmanPNext_eq_rational pStar q r hne]
  dsimp [kalmanPPre]
  rw [Rat.div_def]
  have hinv := Rat.mul_inv_cancel _ hne
  grind

theorem kalman_riccati_contraction {q r pStar p : Rat}
    (hq : 0 < q) (hr : 0 < r) (hpStar : 0 ≤ pStar) (hlt : pStar < p)
    (hfp : pStar * pStar + q * pStar = q * r) :
    pStar < kalmanPNext p q r ∧ kalmanPNext p q r < p := by
  have hden_pos : 0 < kalmanPPre p q + r := by
    dsimp [kalmanPPre]; grind
  have hne : kalmanPPre p q + r ≠ 0 := by grind
  rw [kalmanPNext_eq_rational p q r hne]
  have hr_sub : 0 < r - pStar := by
    have := riccati_pStar_lt_r hq hr hpStar hfp
    grind
  have hp_sub : 0 < p - pStar := by grind
  have hprod1 : 0 < (r - pStar) * (p - pStar) := Rat.mul_pos hr_sub hp_sub
  have hsum_pos : 0 < p + pStar + q := by grind
  have hprod2 : 0 < (p - pStar) * (p + pStar + q) := Rat.mul_pos hp_sub hsum_pos
  refine ⟨?_, ?_⟩
  · rw [Rat.lt_div_iff hden_pos]
    dsimp [kalmanPPre]
    grind
  · rw [Rat.div_lt_iff hden_pos]
    dsimp [kalmanPPre]
    grind

theorem kalman_riccati_monotone_below {q r pStar p : Rat}
    (hq : 0 < q) (hr : 0 < r) (hp : 0 ≤ p) (hlt : p < pStar)
    (hfp : pStar * pStar + q * pStar = q * r) :
    p < kalmanPNext p q r ∧ kalmanPNext p q r < pStar := by
  have hpStar : 0 ≤ pStar := by grind
  have hden_pos : 0 < kalmanPPre p q + r := by
    dsimp [kalmanPPre]; grind
  have hne : kalmanPPre p q + r ≠ 0 := by grind
  rw [kalmanPNext_eq_rational p q r hne]
  have hr_sub : 0 < r - pStar := by
    have := riccati_pStar_lt_r hq hr hpStar hfp
    grind
  have hp_sub : 0 < pStar - p := by grind
  have hsum_pos : 0 < p + pStar + q := by grind
  have hprod1 : 0 < (pStar - p) * (p + pStar + q) := Rat.mul_pos hp_sub hsum_pos
  have hprod2 : 0 < (r - pStar) * (pStar - p) := Rat.mul_pos hr_sub hp_sub
  refine ⟨?_, ?_⟩
  · rw [Rat.lt_div_iff hden_pos]
    dsimp [kalmanPPre]
    grind
  · rw [Rat.div_lt_iff hden_pos]
    dsimp [kalmanPPre]
    grind

theorem kalman_concrete_p1 :
    kalmanPNext 1 (1 / 100) (1 / 10) = 101 / 1110 := by
  have hne : kalmanPPre 1 (1 / 100) + (1 / 10) ≠ 0 := by
    dsimp [kalmanPPre]
    have h1 : (0 : Rat) < 1 / 100 := rat_div_pos (by decide) (by decide)
    have h2 : (0 : Rat) < 1 / 10 := rat_div_pos (by decide) (by decide)
    grind
  rw [kalmanPNext_eq_rational 1 (1 / 100) (1 / 10) hne]
  dsimp [kalmanPPre]
  have hden : (1 : Rat) + 1 / 100 + 1 / 10 ≠ 0 := by
    have h1 : (0 : Rat) < 1 / 100 := rat_div_pos (by decide) (by decide)
    have h2 : (0 : Rat) < 1 / 10 := rat_div_pos (by decide) (by decide)
    grind
  rw [Rat.div_def, Rat.div_def, Rat.div_def, Rat.div_def]
  have hinv1 := Rat.mul_inv_cancel (100 : Rat) (by decide)
  have hinv2 := Rat.mul_inv_cancel (10 : Rat) (by decide)
  have hinv3 := Rat.mul_inv_cancel (1110 : Rat) (by decide)
  have hinv4 := Rat.mul_inv_cancel (1 + 1 * (100 : Rat)⁻¹ + 1 * (10 : Rat)⁻¹) (by
    have := Rat.inv_pos.mpr (show (0 : Rat) < 100 by decide)
    have := Rat.inv_pos.mpr (show (0 : Rat) < 10 by decide)
    grind)
  grind

theorem kalman_concrete_p1_lt_r :
    kalmanPNext 1 (1 / 100) (1 / 10) < 1 / 10 := by
  rw [kalman_concrete_p1]
  have h1 : (0 : Rat) < 1 / 1110 := rat_div_pos (by decide) (by decide)
  have h2 : (0 : Rat) < 1 / 10 := rat_div_pos (by decide) (by decide)
  rw [Rat.div_def, Rat.div_def]
  have hinv1 := Rat.mul_inv_cancel (1110 : Rat) (by decide)
  have hinv2 := Rat.mul_inv_cancel (10 : Rat) (by decide)
  have h1110 : (0 : Rat) < (1110 : Rat)⁻¹ := Rat.inv_pos.mpr (by decide)
  have h10 : (0 : Rat) < (10 : Rat)⁻¹ := Rat.inv_pos.mpr (by decide)
  have hprod : (0 : Rat) < (1110 : Rat)⁻¹ * (10 : Rat)⁻¹ := Rat.mul_pos h1110 h10
  grind

theorem kalman_concrete_decidable :
    mkRat 101 1110 < mkRat 1 10 := by
  decide

end BioRobot.Kalman

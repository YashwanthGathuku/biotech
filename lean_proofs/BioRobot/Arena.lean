import BioRobot.Common

/-!
# T7: Planar Arena Spatial Containment (`ecobot_sim/physics.py:161-162, 181-182, 587-591, 659-660`)

Formalizes robot planar containment inside `[0.07, 1.73] × [0.07, 1.13]` (strict
interior of the `1.8 × 1.2` m arena), including initial state certification and
early return when `not motor_active`.
-/

namespace BioRobot.Arena

open BioRobot.Common

def arenaWidth : Rat := 18 / 10
def arenaHeight : Rat := 12 / 10
def wallMargin : Rat := 7 / 100
def xMin : Rat := 7 / 100
def xMax : Rat := 173 / 100
def yMin : Rat := 7 / 100
def yMax : Rat := 113 / 100

def nextPos (motorActive : Bool) (x y dx dy : Rat) : Rat × Rat :=
  if motorActive then
    (clamp (x + dx) xMin xMax, clamp (y + dy) yMin yMax)
  else
    (x, y)

def initPos : Rat × Rat := (50 / 100, 60 / 100)

theorem initPos_in_box :
    xMin ≤ initPos.1 ∧ initPos.1 ≤ xMax ∧ yMin ≤ initPos.2 ∧ initPos.2 ≤ yMax := by
  dsimp [initPos, xMin, xMax, yMin, yMax]
  have hpos : (0 : Rat) ≤ (100 : Rat)⁻¹ := Rat.le_of_lt (Rat.inv_pos.mpr (by decide))
  rw [Rat.div_def, Rat.div_def, Rat.div_def, Rat.div_def]
  exact ⟨Rat.mul_le_mul_of_nonneg_right (by decide) hpos,
         Rat.mul_le_mul_of_nonneg_right (by decide) hpos,
         Rat.mul_le_mul_of_nonneg_right (by decide) hpos,
         Rat.mul_le_mul_of_nonneg_right (by decide) hpos⟩

theorem nextPos_active_in_box (x y dx dy : Rat) :
    xMin ≤ (nextPos true x y dx dy).1 ∧ (nextPos true x y dx dy).1 ≤ xMax ∧
      yMin ≤ (nextPos true x y dx dy).2 ∧ (nextPos true x y dx dy).2 ≤ yMax := by
  dsimp [nextPos]
  have hx_le : xMin ≤ xMax := by
    dsimp [xMin, xMax]
    rw [Rat.div_def, Rat.div_def]
    exact Rat.mul_le_mul_of_nonneg_right (by decide) (Rat.le_of_lt (Rat.inv_pos.mpr (by decide)))
  have hy_le : yMin ≤ yMax := by
    dsimp [yMin, yMax]
    rw [Rat.div_def, Rat.div_def]
    exact Rat.mul_le_mul_of_nonneg_right (by decide) (Rat.le_of_lt (Rat.inv_pos.mpr (by decide)))
  have hx := clamp_bounds (x + dx) xMin xMax hx_le
  have hy := clamp_bounds (y + dy) yMin yMax hy_le
  exact ⟨hx.1, hx.2, hy.1, hy.2⟩

theorem nextPos_preserves_box (motorActive : Bool) {x y dx dy : Rat}
    (hx0 : xMin ≤ x) (hx1 : x ≤ xMax) (hy0 : yMin ≤ y) (hy1 : y ≤ yMax) :
    xMin ≤ (nextPos motorActive x y dx dy).1 ∧ (nextPos motorActive x y dx dy).1 ≤ xMax ∧
      yMin ≤ (nextPos motorActive x y dx dy).2 ∧ (nextPos motorActive x y dx dy).2 ≤ yMax := by
  cases motorActive
  · dsimp [nextPos]; exact ⟨hx0, hx1, hy0, hy1⟩
  · exact nextPos_active_in_box x y dx dy

theorem nextPos_strict_interior (motorActive : Bool) {x y dx dy : Rat}
    (hx0 : xMin ≤ x) (hx1 : x ≤ xMax) (hy0 : yMin ≤ y) (hy1 : y ≤ yMax) :
    0 < (nextPos motorActive x y dx dy).1 ∧ (nextPos motorActive x y dx dy).1 < arenaWidth ∧
      0 < (nextPos motorActive x y dx dy).2 ∧ (nextPos motorActive x y dx dy).2 < arenaHeight := by
  have hbox := @nextPos_preserves_box motorActive x y dx dy hx0 hx1 hy0 hy1
  have hxmin : 0 < xMin := rat_div_pos (by decide) (by decide)
  have hymin : 0 < yMin := rat_div_pos (by decide) (by decide)
  have hxmax : xMax < arenaWidth := by
    dsimp [xMax, arenaWidth]
    rw [Rat.div_def, Rat.div_def]
    have h100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
    have h10 := Rat.mul_inv_cancel (10 : Rat) (by decide)
    have hpos : (0 : Rat) < (100 : Rat)⁻¹ := Rat.inv_pos.mpr (by decide)
    have hlt : (173 : Rat) * (100 : Rat)⁻¹ < 180 * (100 : Rat)⁻¹ :=
      Rat.mul_lt_mul_of_pos_right (by decide) hpos
    grind
  have hymax : yMax < arenaHeight := by
    dsimp [yMax, arenaHeight]
    rw [Rat.div_def, Rat.div_def]
    have h100 := Rat.mul_inv_cancel (100 : Rat) (by decide)
    have h10 := Rat.mul_inv_cancel (10 : Rat) (by decide)
    have hpos : (0 : Rat) < (100 : Rat)⁻¹ := Rat.inv_pos.mpr (by decide)
    have hlt : (113 : Rat) * (100 : Rat)⁻¹ < 120 * (100 : Rat)⁻¹ :=
      Rat.mul_lt_mul_of_pos_right (by decide) hpos
    grind
  grind

end BioRobot.Arena

set_option warningAsError true

/-!
# TasteTwin TT011 Group-Nash Menu Bargaining, Rawlsian Leximin & Cheapest-Seed Soundness (Pure-Init Lean 4)

## What This File Proves (8 Universal `forall` Theorems, Zero Custom Axioms, Zero `sorryAx`, Zero `decide`)
All 8 theorems below are universal quantified statements proved in Pure-Init Lean 4 (no Mathlib imports,
zero `decide` finite-point checks, zero `sorryAx`), verified via `#print axioms` at the end of the file.

1. `nash2_positive_scale_order_iff`:
   For all integer surpluses `s1 s2 t1 t2 : Int` and strictly positive guest utility scales `c1 > 0, c2 > 0`,
   `(c1 * s1) * (c2 * s2) <= (c1 * t1) * (c2 * t2)` holds if and only if `s1 * s2 <= t1 * t2`
   (affine scale-invariance of the 2-guest log-free Nash Bargaining Product).
2. `nash3_positive_scale_order_iff`:
   For all integer surpluses `s1 s2 s3 t1 t2 t3 : Int` and strictly positive scales `c1 > 0, c2 > 0, c3 > 0`,
   `(c1 * s1) * (c2 * s2) * (c3 * s3) <= (c1 * t1) * (c2 * t2) * (c3 * t3)` holds if and only if
   `s1 * s2 * s3 <= t1 * t2 * t3` (3-guest Nash scale-invariance).
3. `nash2_zero_veto_of_nonpos_surplus`:
   For all utilities and disagreement baselines `u1 d1 u2 d2 : Int`, if guest 1 receives no positive
   surplus (`u1 <= d1`), the clamped 2-guest Nash product `max 0 (u1 - d1) * max 0 (u2 - d2)` is identically `0`.
4. `nash2_beats_minority_crush`:
   Whenever an arithmetic-mean utilitarian slate crushes guest 1 below or at disagreement (`u1_util <= d1`)
   while a balanced slate gives both guests strictly positive surplus (`d1 < u1_bal`, `d2 < u2_bal`),
   the clamped Nash product strictly prefers the balanced slate (`nashProd2 u1_util d1 u2_util d2 < nashProd2 u1_bal d1 u2_bal d2`),
   regardless of how large `u2_util` is.
5. `eu14_union_allergen_veto_sound`:
   For any allergen universe `alpha` and 3 guest exclusion predicates `g1 g2 g3 : alpha -> Prop`,
   if an item's direct-or-trace allergen predicate `item : alpha -> Prop` is disjoint from the union
   `fun a => g1 a \/ g2 a \/ g3 a`, then zero allergens hit any individual guest (`g1`, `g2`, or `g3`).
6. `group_menu_3item_budget_cap_sound`:
   For all non-negative integer micro-USD/cent item costs `c1 c2 c3 >= 0` and budget cap `B`,
   if `c1 + c2 + c3 <= B`, then remaining budget `B - (c1 + c2 + c3)` lies in `[0, B]` (zero cash overrun).
7. `leximin2_strict_min_dominance`:
   Under Rawlsian Leximin fallback, if candidate B strictly improves the worst-off guest's normalized
   net utility over candidate A (`min a1 a2 < min b1 b2`), then both `b1` and `b2` strictly exceed `min a1 a2`.
8. `cheapest_pair_seed_feasibility`:
   If sorted eligible prices satisfy `p0 <= p1` and `p1 <= p2`, and ANY 2-item subset among `{0, 1, 2}`
   fits within budget `B` (`p0 + p2 <= B` or `p1 + p2 <= B` or `p0 + p1 <= B`), then the cheapest 2-item seed
   `p0 + p1 <= B` is unconditionally feasible (closing false `BUDGET_INFEASIBLE` in `CE-TT11-4`).

## What This File Does NOT Prove
- Floating-point cosine rounding error prior to rational `UTILITY_SCALE = 1_000_000` quantization.
- NP-hard global optimality of greedy + 1-swap search when `eligible_count > exact_audit_max_pool`.
- Clinical allergen cross-contamination outside declared `allergens` and `may_contain` fields.
-/

namespace TasteTwinGroupNashFormal

def clampNonneg (x : Int) : Int :=
  if 0 <= x then x else 0

def nashProd2 (u1 d1 u2 d2 : Int) : Int :=
  clampNonneg (u1 - d1) * clampNonneg (u2 - d2)

theorem mul_le_mul_pos_left_iff (k x y : Int) (hk : 0 < k) :
    k * x <= k * y <-> x <= y := by
  constructor
  · intro hle
    by_cases hxy : x <= y
    · exact hxy
    · have hgt : y < x := by omega
      have hdiff : 0 < x - y := by omega
      have hprod : 0 < k * (x - y) := Int.mul_pos hk hdiff
      have hexp : k * (x - y) = k * x - k * y := Int.mul_sub k x y
      rw [hexp] at hprod
      omega
  · intro hxy
    have hdiff : 0 <= y - x := by omega
    have hk0 : 0 <= k := by omega
    have hprod : 0 <= k * (y - x) := Int.mul_nonneg hk0 hdiff
    have hexp : k * (y - x) = k * y - k * x := Int.mul_sub k y x
    rw [hexp] at hprod
    omega

theorem scale_prod2_ident (c1 c2 x1 x2 : Int) :
    (c1 * x1) * (c2 * x2) = (c1 * c2) * (x1 * x2) := by
  rw [← Int.mul_assoc (c1 * x1) c2 x2]
  rw [Int.mul_assoc c1 x1 c2]
  rw [Int.mul_comm x1 c2]
  rw [← Int.mul_assoc c1 c2 x1]
  rw [Int.mul_assoc (c1 * c2) x1 x2]

theorem nash2_positive_scale_order_iff
    (s1 s2 t1 t2 c1 c2 : Int)
    (hc1 : 0 < c1)
    (hc2 : 0 < c2) :
    (c1 * s1) * (c2 * s2) <= (c1 * t1) * (c2 * t2) <-> s1 * s2 <= t1 * t2 := by
  rw [scale_prod2_ident c1 c2 s1 s2, scale_prod2_ident c1 c2 t1 t2]
  exact mul_le_mul_pos_left_iff (c1 * c2) (s1 * s2) (t1 * t2) (Int.mul_pos hc1 hc2)

theorem scale_prod3_ident (c1 c2 c3 x1 x2 x3 : Int) :
    ((c1 * x1) * (c2 * x2)) * (c3 * x3) = ((c1 * c2) * c3) * ((x1 * x2) * x3) := by
  rw [scale_prod2_ident c1 c2 x1 x2]
  exact scale_prod2_ident (c1 * c2) c3 (x1 * x2) x3

theorem nash3_positive_scale_order_iff
    (s1 s2 s3 t1 t2 t3 c1 c2 c3 : Int)
    (hc1 : 0 < c1)
    (hc2 : 0 < c2)
    (hc3 : 0 < c3) :
    ((c1 * s1) * (c2 * s2)) * (c3 * s3) <= ((c1 * t1) * (c2 * t2)) * (c3 * t3) <->
      (s1 * s2) * s3 <= (t1 * t2) * t3 := by
  rw [scale_prod3_ident c1 c2 c3 s1 s2 s3, scale_prod3_ident c1 c2 c3 t1 t2 t3]
  have hc123 : 0 < (c1 * c2) * c3 := Int.mul_pos (Int.mul_pos hc1 hc2) hc3
  exact mul_le_mul_pos_left_iff ((c1 * c2) * c3) ((s1 * s2) * s3) ((t1 * t2) * t3) hc123

theorem clampNonneg_eq_zero_of_nonpos (x : Int) (hx : x <= 0) : clampNonneg x = 0 := by
  unfold clampNonneg
  split <;> omega

theorem clampNonneg_eq_self_of_nonneg (x : Int) (hx : 0 <= x) : clampNonneg x = x := by
  unfold clampNonneg
  split <;> omega

theorem nash2_zero_veto_of_nonpos_surplus
    (u1 d1 u2 d2 : Int)
    (h_veto : u1 <= d1) :
    nashProd2 u1 d1 u2 d2 = 0 := by
  unfold nashProd2
  have hz : clampNonneg (u1 - d1) = 0 := clampNonneg_eq_zero_of_nonpos (u1 - d1) (by omega)
  rw [hz, Int.zero_mul]

theorem nash2_beats_minority_crush
    (u1_util u2_util u1_bal u2_bal d1 d2 : Int)
    (h_crush : u1_util <= d1)
    (h_bal1 : d1 < u1_bal)
    (h_bal2 : d2 < u2_bal) :
    nashProd2 u1_util d1 u2_util d2 < nashProd2 u1_bal d1 u2_bal d2 := by
  have h_zero : nashProd2 u1_util d1 u2_util d2 = 0 :=
    nash2_zero_veto_of_nonpos_surplus u1_util d1 u2_util d2 h_crush
  rw [h_zero]
  unfold nashProd2
  rw [clampNonneg_eq_self_of_nonneg (u1_bal - d1) (by omega)]
  rw [clampNonneg_eq_self_of_nonneg (u2_bal - d2) (by omega)]
  exact Int.mul_pos (by omega) (by omega)

theorem eu14_union_allergen_veto_sound
    {alpha : Type}
    (item g1 g2 g3 : alpha -> Prop)
    (h_disjoint : ∀ a : alpha, item a -> ¬ (g1 a ∨ g2 a ∨ g3 a)) :
    (∀ a, item a -> ¬ g1 a) ∧ (∀ a, item a -> ¬ g2 a) ∧ (∀ a, item a -> ¬ g3 a) := by
  refine ⟨?_, ?_, ?_⟩
  · intro a ha hg1
    exact h_disjoint a ha (Or.inl hg1)
  · intro a ha hg2
    exact h_disjoint a ha (Or.inr (Or.inl hg2))
  · intro a ha hg3
    exact h_disjoint a ha (Or.inr (Or.inr hg3))

theorem group_menu_3item_budget_cap_sound
    (c1 c2 c3 budget : Int)
    (hc1 : 0 <= c1)
    (hc2 : 0 <= c2)
    (hc3 : 0 <= c3)
    (h_cap : c1 + c2 + c3 <= budget) :
    0 <= budget - (c1 + c2 + c3) ∧ budget - (c1 + c2 + c3) <= budget := by
  omega

def minInt (a b : Int) : Int :=
  if a <= b then a else b

theorem leximin2_strict_min_dominance
    (a1 a2 b1 b2 : Int)
    (h_imp : minInt a1 a2 < minInt b1 b2) :
    minInt a1 a2 < b1 ∧ minInt a1 a2 < b2 := by
  unfold minInt at *
  split at h_imp <;> split at h_imp <;> omega

theorem cheapest_pair_seed_feasibility
    (p0 p1 p2 budget : Int)
    (h01 : p0 <= p1)
    (h12 : p1 <= p2)
    (h_any : p0 + p1 <= budget ∨ p0 + p2 <= budget ∨ p1 + p2 <= budget) :
    p0 + p1 <= budget := by
  rcases h_any with h | h | h <;> omega

#print axioms nash2_positive_scale_order_iff
#print axioms nash3_positive_scale_order_iff
#print axioms nash2_zero_veto_of_nonpos_surplus
#print axioms nash2_beats_minority_crush
#print axioms eu14_union_allergen_veto_sound
#print axioms group_menu_3item_budget_cap_sound
#print axioms leximin2_strict_min_dominance
#print axioms cheapest_pair_seed_feasibility

end TasteTwinGroupNashFormal

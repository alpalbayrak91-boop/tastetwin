/-!
# TasteTwin Lock-80 Credit Shield, Scaled Aitchison CLR & Discrete Simplex Repair (Pure-Init Lean 4)

## What This File Proves (8 Universal `forall` Theorems over `Int`, Zero Custom Axioms, Zero `sorryAx`, Zero `decide`)
All theorems below are proved universally using `omega` and ring rewrites over `Int`,
depending on zero non-standard axioms (verified via `#print axioms` below).

1. `lock80_pass_preserves_20pct_reserve`:
   For all `ini rem cost : Int`, if `ini > 0` and the Lock-80 guard `not (rem - cost < 0 or 5 * (rem - cost) < ini)`
   passes, then `rem - cost >= 0` (zero cash outflow) and `5 * (rem - cost) >= ini` (at least 20% credit reserve remains).
2. `lock80_exact_boundary_dichotomy`:
   For all `ini post : Int`, if `5 * post = ini`, then `post` passes Lock-80 (`not (5 * post < ini)`), whereas
   1 micro-USD lower (`post - 1`) strictly triggers Lock-80 (`5 * (post - 1) < ini`).
3. `lock80_fail_closed_envelope`:
   For all `ini rem cost : Int`, if `0 <= rem`, `rem <= ini`, and `0 <= cost`, the post-state
   `if (rem - cost < 0 or 5 * (rem - cost) < ini) then rem else rem - cost` is always bounded in `[0, ini]`.
4. `clr6_centered_sum_zero`:
   For all 6-axis integer log-vectors `(l0, l1, l2, l3, l4, l5)`, the 6-scaled Centered Log-Ratio (CLR)
   coordinates `c_i = 6 * l_i - (l0 + l1 + l2 + l3 + l4 + l5)` sum identically to `0`.
5. `clr6_additive_log_shift_invariance`:
   For all 6-axis log-vectors `(l0..l5)` and any common log-scale shift `s : Int` (representing multiplicative
   simplex closure scaling `exp(s) * x`), every 6-scaled CLR coordinate is identically invariant.
6. `clr6_perturbation_additivity`:
   For all 6-axis log-vectors `(l0..l5)` and perturbation log-vectors `(p0..p5)`, Aitchison simplex
   perturbation maps homomorphically to exact coordinate-wise addition in 6-scaled CLR space.
7. `subcompositional_sq_dominance_6d`:
   For all 6-axis difference vectors `(d0..d5 : Int)`, any 3-axis subcompositional squared distance
   `d0*d0 + d1*d1 + d2*d2` is bounded above by the full 6-axis squared distance.
8. `discrete_simplex_pairwise_repair_invariance_and_cost_drop`:
   For all 4-component discrete 0.0001-grid integer weight vectors `(w0, w1, w2, w3)` summing to `10000`
   within box bounds `[lo_i, hi_i]`, transferring 1 grid unit from donor `w0` (`lo0 <= w0 - 1`) to strictly
   cheaper receiver `w1` (`w1 + 1 <= hi1`, `c1 < c0`) preserves exact `10000` simplex sum, preserves all
   4 box intervals, and strictly reduces total integer dot-product cost by `c0 - c1 > 0`.

## What This File Does NOT Prove
- IEEE-754 binary64 floating-point rounding error of transcendental `math.log` / `math.exp` in Python/JS.
- External Deepgram Nova-2 HTTP network latency or speech recognition accuracy.
- Global optimality rate of continuous Frank-Wolfe iterations prior to discrete grid quantization.
-/

namespace TasteTwinFormal

def lock80Triggered (ini rem cost : Int) : Prop :=
  rem - cost < 0 ∨ 5 * (rem - cost) < ini

theorem lock80_pass_preserves_20pct_reserve
    (ini rem cost : Int)
    (_h_ini : ini > 0)
    (h_pass : ¬ lock80Triggered ini rem cost) :
    rem - cost ≥ 0 ∧ 5 * (rem - cost) ≥ ini := by
  unfold lock80Triggered at h_pass
  omega

theorem lock80_exact_boundary_dichotomy
    (ini post : Int)
    (h_eq : 5 * post = ini) :
    ¬ (5 * post < ini) ∧ 5 * (post - 1) < ini := by
  omega

theorem lock80_fail_closed_envelope
    (ini rem cost : Int)
    (h_rem_nonneg : 0 ≤ rem)
    (h_rem_le_ini : rem ≤ ini)
    (h_cost_nonneg : 0 ≤ cost) :
    let post := rem - cost
    let rem_after := if (post < 0 ∨ 5 * post < ini) then rem else post
    0 ≤ rem_after ∧ rem_after ≤ ini := by
  dsimp
  split <;> omega

def clr6Scaled0 (l0 l1 l2 l3 l4 l5 : Int) : Int := 6 * l0 - (l0 + l1 + l2 + l3 + l4 + l5)
def clr6Scaled1 (l0 l1 l2 l3 l4 l5 : Int) : Int := 6 * l1 - (l0 + l1 + l2 + l3 + l4 + l5)
def clr6Scaled2 (l0 l1 l2 l3 l4 l5 : Int) : Int := 6 * l2 - (l0 + l1 + l2 + l3 + l4 + l5)
def clr6Scaled3 (l0 l1 l2 l3 l4 l5 : Int) : Int := 6 * l3 - (l0 + l1 + l2 + l3 + l4 + l5)
def clr6Scaled4 (l0 l1 l2 l3 l4 l5 : Int) : Int := 6 * l4 - (l0 + l1 + l2 + l3 + l4 + l5)
def clr6Scaled5 (l0 l1 l2 l3 l4 l5 : Int) : Int := 6 * l5 - (l0 + l1 + l2 + l3 + l4 + l5)

theorem clr6_centered_sum_zero (l0 l1 l2 l3 l4 l5 : Int) :
    clr6Scaled0 l0 l1 l2 l3 l4 l5 +
    clr6Scaled1 l0 l1 l2 l3 l4 l5 +
    clr6Scaled2 l0 l1 l2 l3 l4 l5 +
    clr6Scaled3 l0 l1 l2 l3 l4 l5 +
    clr6Scaled4 l0 l1 l2 l3 l4 l5 +
    clr6Scaled5 l0 l1 l2 l3 l4 l5 = 0 := by
  unfold clr6Scaled0 clr6Scaled1 clr6Scaled2 clr6Scaled3 clr6Scaled4 clr6Scaled5
  omega

theorem clr6_additive_log_shift_invariance (l0 l1 l2 l3 l4 l5 s : Int) :
    clr6Scaled0 (l0 + s) (l1 + s) (l2 + s) (l3 + s) (l4 + s) (l5 + s) = clr6Scaled0 l0 l1 l2 l3 l4 l5 ∧
    clr6Scaled1 (l0 + s) (l1 + s) (l2 + s) (l3 + s) (l4 + s) (l5 + s) = clr6Scaled1 l0 l1 l2 l3 l4 l5 ∧
    clr6Scaled2 (l0 + s) (l1 + s) (l2 + s) (l3 + s) (l4 + s) (l5 + s) = clr6Scaled2 l0 l1 l2 l3 l4 l5 ∧
    clr6Scaled3 (l0 + s) (l1 + s) (l2 + s) (l3 + s) (l4 + s) (l5 + s) = clr6Scaled3 l0 l1 l2 l3 l4 l5 ∧
    clr6Scaled4 (l0 + s) (l1 + s) (l2 + s) (l3 + s) (l4 + s) (l5 + s) = clr6Scaled4 l0 l1 l2 l3 l4 l5 ∧
    clr6Scaled5 (l0 + s) (l1 + s) (l2 + s) (l3 + s) (l4 + s) (l5 + s) = clr6Scaled5 l0 l1 l2 l3 l4 l5 := by
  unfold clr6Scaled0 clr6Scaled1 clr6Scaled2 clr6Scaled3 clr6Scaled4 clr6Scaled5
  omega

theorem clr6_perturbation_additivity (l0 l1 l2 l3 l4 l5 p0 p1 p2 p3 p4 p5 : Int) :
    clr6Scaled0 (l0 + p0) (l1 + p1) (l2 + p2) (l3 + p3) (l4 + p4) (l5 + p5) =
      clr6Scaled0 l0 l1 l2 l3 l4 l5 + clr6Scaled0 p0 p1 p2 p3 p4 p5 ∧
    clr6Scaled1 (l0 + p0) (l1 + p1) (l2 + p2) (l3 + p3) (l4 + p4) (l5 + p5) =
      clr6Scaled1 l0 l1 l2 l3 l4 l5 + clr6Scaled1 p0 p1 p2 p3 p4 p5 ∧
    clr6Scaled2 (l0 + p0) (l1 + p1) (l2 + p2) (l3 + p3) (l4 + p4) (l5 + p5) =
      clr6Scaled2 l0 l1 l2 l3 l4 l5 + clr6Scaled2 p0 p1 p2 p3 p4 p5 ∧
    clr6Scaled3 (l0 + p0) (l1 + p1) (l2 + p2) (l3 + p3) (l4 + p4) (l5 + p5) =
      clr6Scaled3 l0 l1 l2 l3 l4 l5 + clr6Scaled3 p0 p1 p2 p3 p4 p5 ∧
    clr6Scaled4 (l0 + p0) (l1 + p1) (l2 + p2) (l3 + p3) (l4 + p4) (l5 + p5) =
      clr6Scaled4 l0 l1 l2 l3 l4 l5 + clr6Scaled4 p0 p1 p2 p3 p4 p5 ∧
    clr6Scaled5 (l0 + p0) (l1 + p1) (l2 + p2) (l3 + p3) (l4 + p4) (l5 + p5) =
      clr6Scaled5 l0 l1 l2 l3 l4 l5 + clr6Scaled5 p0 p1 p2 p3 p4 p5 := by
  unfold clr6Scaled0 clr6Scaled1 clr6Scaled2 clr6Scaled3 clr6Scaled4 clr6Scaled5
  omega

theorem int_sq_nonneg (x : Int) : 0 ≤ x * x := by
  cases Int.le_total 0 x with
  | inl h => exact Int.mul_nonneg h h
  | inr h =>
    have hneg : 0 ≤ -x := by omega
    have hmul : 0 ≤ (-x) * (-x) := Int.mul_nonneg hneg hneg
    have heq : (-x) * (-x) = x * x := by
      rw [Int.neg_mul, Int.mul_neg, Int.neg_neg]
    rw [← heq]
    exact hmul

theorem subcompositional_sq_dominance_6d (d0 d1 d2 d3 d4 d5 : Int) :
    d0 * d0 + d1 * d1 + d2 * d2 ≤
    d0 * d0 + d1 * d1 + d2 * d2 + d3 * d3 + d4 * d4 + d5 * d5 := by
  have h3 : 0 ≤ d3 * d3 := int_sq_nonneg d3
  have h4 : 0 ≤ d4 * d4 := int_sq_nonneg d4
  have h5 : 0 ≤ d5 * d5 := int_sq_nonneg d5
  omega

theorem discrete_simplex_pairwise_repair_invariance_and_cost_drop
    (w0 w1 w2 w3 lo0 hi0 lo1 hi1 lo2 hi2 lo3 hi3 c0 c1 c2 c3 : Int)
    (h_sum : w0 + w1 + w2 + w3 = 10000)
    (h_b0 : lo0 ≤ w0 - 1 ∧ w0 ≤ hi0)
    (h_b1 : lo1 ≤ w1 ∧ w1 + 1 ≤ hi1)
    (h_b2 : lo2 ≤ w2 ∧ w2 ≤ hi2)
    (h_b3 : lo3 ≤ w3 ∧ w3 ≤ hi3)
    (h_cheaper : c1 < c0) :
    let w0' := w0 - 1
    let w1' := w1 + 1
    (w0' + w1' + w2 + w3 = 10000) ∧
    (lo0 ≤ w0' ∧ w0' ≤ hi0) ∧
    (lo1 ≤ w1' ∧ w1' ≤ hi1) ∧
    (lo2 ≤ w2 ∧ w2 ≤ hi2) ∧
    (lo3 ≤ w3 ∧ w3 ≤ hi3) ∧
    (w0' * c0 + w1' * c1 + w2 * c2 + w3 * c3 < w0 * c0 + w1 * c1 + w2 * c2 + w3 * c3) := by
  dsimp
  have h_diff : (w0 - 1) * c0 + (w1 + 1) * c1 =
      (w0 * c0 + w1 * c1) - c0 + c1 := by
    rw [Int.sub_mul, Int.add_mul, Int.one_mul, Int.one_mul]
    omega
  refine ⟨by omega, by omega, by omega, h_b2, h_b3, ?_⟩
  omega

#print axioms lock80_pass_preserves_20pct_reserve
#print axioms lock80_exact_boundary_dichotomy
#print axioms lock80_fail_closed_envelope
#print axioms clr6_centered_sum_zero
#print axioms clr6_additive_log_shift_invariance
#print axioms clr6_perturbation_additivity
#print axioms subcompositional_sq_dominance_6d
#print axioms discrete_simplex_pairwise_repair_invariance_and_cost_drop

end TasteTwinFormal

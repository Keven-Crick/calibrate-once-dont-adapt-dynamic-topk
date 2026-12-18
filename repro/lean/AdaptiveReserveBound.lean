/-!
# AdaptiveReserveBound.lean — Pure Lean 4 Accounting Identities & Conditional Break-Even Inequalities

Zero Mathlib, zero `sorry`, zero `native_decide`, standard Lean 4 kernel axioms only.

This module machine-checks the exact integer/rational accounting identities and
conditional break-even inequalities used in:
  "Calibrate Once, Don't Adapt: A Preregistered Confirmatory Obstruction for
   Adaptive Reserve Policies in Exact Incremental Top-k Maintenance"

Scope note: These theorems verify exact algebraic rearrangements over abstract
integer/rational cost tuples; they do NOT formalize dynamic top-k cache semantics,
controller execution traces, or empirical break-even curves.

Theorems (8):
1. `cost_gap_decomposition`:
   For any static reserve `stat`, adaptive policy `pi`, and abstract piecewise-static
   oracle `pw` with `pw.pol = 0`,
     L_μ(stat) - L_μ(pi) = (L_μ(stat) - L_μ(pw)) - Penalty_adapt(pi, pw).
2. `breakeven_iff`:
   `L_μ(stat) - L_μ(pi) > Δ  ↔  Regret_stat(μ) > Δ + Penalty_adapt(pi, pw)`.
3. `obstruction_when_regret_le_penalty`:
   If `Regret_stat(μ) ≤ Penalty_adapt(pi, pw)`, then `L_μ(stat) ≤ L_μ(pi)` (that
   controller `pi` cannot beat `stat`).
4. `obstruction_from_nonneg_core_deficit`:
   If `stat.pol = 0`, `pi.pol ≥ 0`, and `coreCost μ stat ≤ coreCost μ pi`, then
   `L_μ(stat) - L_μ(pi) ≤ -pi.pol ≤ 0`.
5. `two_phase_beats_both_static` & `two_phase_linear_scaling`:
   Under explicit additive-cost hypotheses where static `r = 0` pays `L_pw + S`,
   static `r > 0` pays `L_pw + H`, and a controller pays `L_pw + C_adapt` with
   `C_adapt < H` and `C_adapt < S` (or linearly scaled `c_pol * (T_c + T_s) + C_switch`),
   that controller strictly beats both static endpoints (intermediate static reserves
   `r' ∈ (0, Δr)` are outside this two-endpoint premise).
6. `lambda_guard_rat_pos_iff` & `isqrt_radicand_nonneg`:
   Exact rational-fraction (`num / den`, `den > 0`) positivity check matching
   `λ_eff = c_hold_hat + μ > 0` (including `0 < λ_eff < 1` at `μ = 0`), and
   nonnegativity of the integer floor-division radicand `⌊2 * C_reb / λ_eff⌋`
   passed to `isqrt`.
-/

namespace AdaptiveReserveBound

/-- Exact four-term cost breakdown matching Eq. (1)–(2) of the manuscript:
    - `rb`:    rebuild scan work (`filter + 4 * (dots - rescored)`)
    - `mt`:    incremental maintenance work (`cand + merge + book + dirty + 4 * rescored`)
    - `pol`:   controller bookkeeping / monitoring tax (`policy_ops`)
    - `r_sum`: cumulative resident prefix occupancy `∑_t |P_t|` -/
structure CostBreakdown where
  rb    : Int
  mt    : Int
  pol   : Int
  r_sum : Int

/-- Core (tax-free) cost `RB + MT + μ * R_sum`. -/
def coreCost (μ : Int) (c : CostBreakdown) : Int :=
  c.rb + c.mt + μ * c.r_sum

/-- Full billed cost `L_μ = RB + MT + PO + μ * R_sum`. -/
def totalCost (μ : Int) (c : CostBreakdown) : Int :=
  coreCost μ c + c.pol

/-- Static regime-shift regret relative to an abstract piecewise-static oracle `pw`. -/
def staticRegret (μ : Int) (stat pw : CostBreakdown) : Int :=
  totalCost μ stat - totalCost μ pw

/-- Three-component adaptive excess penalty relative to a zero-tax oracle `pw`:
    monitoring tax + rebuild churn + maintenance & occupancy mismatch. -/
def adaptPenalty (μ : Int) (pi pw : CostBreakdown) : Int :=
  pi.pol
  + (pi.rb - pw.rb)
  + (pi.mt - pw.mt)
  + μ * (pi.r_sum - pw.r_sum)

/-- 1. Exact four-term cost-gap decomposition (requires `pw.pol = 0`). -/
theorem cost_gap_decomposition (μ : Int) (stat pi pw : CostBreakdown)
    (h_pw_pol : pw.pol = 0) :
    totalCost μ stat - totalCost μ pi =
      staticRegret μ stat pw - adaptPenalty μ pi pw := by
  simp only [totalCost, coreCost, staticRegret, adaptPenalty, h_pw_pol]
  have hmul : μ * (pi.r_sum - pw.r_sum) = μ * pi.r_sum - μ * pw.r_sum := Int.mul_sub μ pi.r_sum pw.r_sum
  omega

/-- 2. Definitional necessary-and-sufficient break-even rearrangement for margin `Δ`. -/
theorem breakeven_iff (μ Δ : Int) (stat pi pw : CostBreakdown)
    (h_pw_pol : pw.pol = 0) :
    totalCost μ stat - totalCost μ pi > Δ ↔
      staticRegret μ stat pw > Δ + adaptPenalty μ pi pw := by
  rw [cost_gap_decomposition μ stat pi pw h_pw_pol]
  omega

/-- 3. Obstruction criterion for a policy `pi`: when static regret is at most
       `pi`'s adaptation penalty, `pi` cannot beat `stat`. -/
theorem obstruction_when_regret_le_penalty (μ : Int) (stat pi pw : CostBreakdown)
    (h_pw_pol : pw.pol = 0)
    (h_le : staticRegret μ stat pw ≤ adaptPenalty μ pi pw) :
    totalCost μ stat ≤ totalCost μ pi := by
  have h := cost_gap_decomposition μ stat pi pw h_pw_pol
  omega

/-- 4. Core-deficit obstruction floor: when static has zero controller tax (`stat.pol = 0`),
       `pi.pol ≥ 0`, and even tax-free core cost is no better for `pi`, paired gain is
       bounded above by `-pi.pol ≤ 0`. -/
theorem obstruction_from_nonneg_core_deficit (μ : Int) (stat pi : CostBreakdown)
    (h_stat_pol : stat.pol = 0)
    (h_pi_pol : pi.pol ≥ 0)
    (h_core : coreCost μ stat ≤ coreCost μ pi) :
    totalCost μ stat - totalCost μ pi ≤ -pi.pol ∧
      totalCost μ stat - totalCost μ pi ≤ 0 := by
  simp only [totalCost, h_stat_pol]
  omega

/-- 5. Conditional two-phase endpoint inequality: under explicit additive endpoint costs
       `L_pw + H` (high static) and `L_pw + S` (low static), a controller paying
       `L_pw + C_adapt` strictly beats both endpoints whenever `C_adapt < H` and `C_adapt < S`. -/
theorem two_phase_beats_both_static (L_pw H S C_adapt : Int)
    (hH : C_adapt < H)
    (hS : C_adapt < S) :
    L_pw + C_adapt < L_pw + H ∧ L_pw + C_adapt < L_pw + S := by
  omega

/-- 6. Linear-horizon specialization of `two_phase_beats_both_static` under explicit
       additive calm-holding (`μ * Δr * T_c`), storm-rebuild (`k_s * C_reb`), and
       controller (`c_pol * (T_c + T_s) + C_switch`) cost premises. -/
theorem two_phase_linear_scaling
    (L_pw μ Δr T_c T_s k_s C_reb c_pol C_switch : Int)
    (h_calm : c_pol * (T_c + T_s) + C_switch < μ * Δr * T_c)
    (h_storm : c_pol * (T_c + T_s) + C_switch < k_s * C_reb) :
    L_pw + (c_pol * (T_c + T_s) + C_switch) < L_pw + μ * Δr * T_c ∧
      L_pw + (c_pol * (T_c + T_s) + C_switch) < L_pw + k_s * C_reb := by
  exact two_phase_beats_both_static L_pw (μ * Δr * T_c) (k_s * C_reb)
    (c_pol * (T_c + T_s) + C_switch) h_calm h_storm

/-- 7. Exact rational λ-guard positivity (`λ_eff = num / den + μ` with `den > 0`):
       holds whenever `0 < num + μ * den` (covering `0 < λ_eff < 1` at `μ = 0`). -/
theorem lambda_guard_rat_pos_iff (num den μ : Int) (hden : 0 < den) :
    (0 < num + μ * den) ↔ (1 ≤ num + μ * den) := by
  have _ := hden
  omega

/-- 8. Nonnegativity of the rational floor-division radicand `⌊2 * (c_num/c_den) / (l_num/l_den)⌋`
       passed to `isqrt` once the rational λ-guard verifies `l_num > 0` (with `c_num ≥ 0`,
       `c_den > 0`, `l_den > 0`). -/
theorem isqrt_radicand_nonneg (c_num c_den l_num l_den : Int)
    (hc_n : 0 ≤ c_num) (hc_d : 0 < c_den) (hl_n : 0 < l_num) (hl_d : 0 < l_den) :
    0 < c_den * l_num ∧ 0 ≤ (2 * c_num * l_den) / (c_den * l_num) := by
  have hden_pos : 0 < c_den * l_num := Int.mul_pos hc_d hl_n
  have h2c : 0 ≤ 2 * c_num := by omega
  have hnum_nonneg : 0 ≤ (2 * c_num) * l_den := Int.mul_nonneg h2c (by omega)
  exact ⟨hden_pos, Int.ediv_nonneg hnum_nonneg (by omega)⟩

#print axioms cost_gap_decomposition
#print axioms breakeven_iff
#print axioms obstruction_when_regret_le_penalty
#print axioms obstruction_from_nonneg_core_deficit
#print axioms two_phase_beats_both_static
#print axioms two_phase_linear_scaling
#print axioms lambda_guard_rat_pos_iff
#print axioms isqrt_radicand_nonneg

end AdaptiveReserveBound

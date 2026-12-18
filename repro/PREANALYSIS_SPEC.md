# Frozen Internal Pre-Analysis Specification (Stage 1b Calibration & Stage 2 Confirmation)

**Transparency Note:** This protocol was internally pre-specified and frozen prior to executing any confirmatory Stage 2 seed. It was **not** externally timestamped on a third-party public registry (e.g., OSF or AsPredicted). All confirmatory receipts, disjoint seed blocks, frozen rational constants, and executable simulation code (`src/sim_harness.py`) are bundled in `repro/` for full independent audit.

## 1. Fixed Problem Parameters & Deterministic Billing Proxy
- Bank size $N_0 = 256$, feature dimension $D = 4$, top-$k$ size $k = 5$, reserve domain $r \in \{0, \dots, 30\}$, initial eligibility $75\%$.
- Canonical key order: $\kappa(i) = (-q^\top v_i, i)$ (score descending, lowest ID tie-break).
- Deterministic full-list billing proxy:
  - $W = \mathrm{RB} + \mathrm{MT} + \mathrm{PO}$, with $\mathrm{RB} = \mathrm{filter} + 4(\mathrm{dots} - \mathrm{rescored})$, $\mathrm{MT} = \mathrm{cand} + \mathrm{merge} + \mathrm{book} + \mathrm{dirty} + 4\,\mathrm{rescored}$ (`merge = dirty = 0` under the full-list proxy), $\mathrm{PO} = \mathrm{policy\_ops}$ (`0` for static reserves).
  - Objective: $L_\mu(\pi) = W(\pi) + \mu R_{\mathrm{sum}}(\pi)$ for $\mu \in \{0, 5, 25\}$, where $R_{\mathrm{sum}} = \sum_{t=0}^{T-1} |\mathcal{P}_t|$.

## 2. Disjoint Seed Blocks
- **Phase 1a Diagnostic (disjoint):** `20273201`, `20273202` ($T = 64$).
- **Stage 1b Calibration (64 seeds, 1,984 static runs):**
  - `R1`: `20274101..20274116` ($T = 64$)
  - `R2`: `20274201..20274216` ($T = 256$)
  - `R3`: `20274301..20274316` ($T = 256$)
  - `R4`: `20274401..20274416` ($T = 256$)
- **Stage 2 Confirmatory Evaluation (64 fresh disjoint seeds, 2,560 runs, 532,480 per-version checks):**
  - `R1`: `20275101..20275116`
  - `R2`: `20275201..20275216`
  - `R3`: `20275301..20275316`
  - `R4`: `20275401..20275416`

## 3. Frozen Calibration Constants (Stage 1b -> `receipts/stage1b/stage1b_manifest.json`)
- $r^\star_{\mathrm{cal}}[R][\mu] = \arg\min_{r \in 0..30} \overline{L}_\mu(r)$ (smallest-$r$ tie-break), with minimum $L^\star_{\mathrm{cal}}$.
- $C_{\mathrm{reb}} = \sum \mathrm{RB} / \sum \mathrm{rebuilds}$ (exact `Fraction`).
- $\hat{c}_{\mathrm{hold}}$ = unweighted OLS slope of `candidate_keys` on `R_sum` across all 496 static rows (exact `Fraction`, used only as a controller input, never billed to $W$).
- Positive decision margin $\Delta[R][\mu] = \max(C_{\mathrm{reb}}/4, L^\star_{\mathrm{cal}}/20)$.
- Rational $\lambda$-guard: $\lambda_{\mathrm{eff}} = \hat{c}_{\mathrm{hold}} + \mu > 0$ checked prior to floor-division and integer square root $r_{\max} = \mathrm{clamp}(\lfloor\sqrt{\lfloor 2 C_{\mathrm{reb}} / \lambda_{\mathrm{eff}} \rfloor}\rfloor - 1, 0, 30)$.

## 4. Frozen Confirmatory Ladder & Statistical Gating Rules (Per Regime $R$, Never Pooled)
- **Tested causal ladder (all cold-started at $r_0 = 0$):** `A0` (8-version window), `A1` ($O(1)$ ring parity), `A2` (deferred shrink), `A3(μ)` (EOQ + ski-rental + onset doubling + $\lambda$-guard), `A4(μ)` (`A3(μ)` + score-gap prefix shaping + boundary tie completion with forced-split fallback).
- **Single per-regime gating family ($m = 15$):** `{A3, A4, A0, A1, A2} × {0, 5, 25}`.
- **Report-only global primary audit ($m = 24$, non-gating):** `{A3, A4} × {0, 5, 25} × {R1, R2, R3, R4}`.
- **Paired gain:** $g_i = L_\mu(r^\star_{\mathrm{cal}}, s_i) - L_\mu(\mathrm{arm}, s_i)$ for $i = 1, \dots, 16$, targeting conditional mean $\theta = \mathbb{E}[g \mid r^\star_{\mathrm{cal}}, \Delta]$.
- **Test statistics:** Paired $t$-statistic $t = (\bar{g} - \Delta)/(s/4)$ ($\nu = 15$) and shared-index studentized bootstrap ($B = 10{,}000$) with Phipson-Smyth adjustment $(1 + \#)/(B + 1)$ and $p_{\mathrm{valid}} = \max(p_t, p_{\mathrm{boot}})$.
- **Per-regime verdicts:**
  - `POSITIVE`: At least one of the 15 pairs passes Holm step-down at FWER $0.05$ on $H_{0,\mathrm{pos}}: \theta \le \Delta$, passes the descriptive static-dominance gate $\overline{L}_\mu(\mathrm{arm}) < \min_{r \in 0..30} \overline{L}_\mu(r) - \Delta$, and incurs 0 exactness witnesses.
  - `OBSTRUCTION`: All 15 pairs reject $H_{0,\mathrm{obs}}: \theta \ge \Delta$ at $p_{\mathrm{valid}} \le 0.05$ each (Berger's intersection-union test).
  - `INCONCLUSIVE`: Neither criterion met.

## 5. Hermetic Separation of Post-Hoc Exploratory Analysis
- All Part A (`mu ∈ {0, 1, 2, 5, 10, 25, 50, 100, 200}`, `A_low`, delay counters) and Part B (constructed alternating `CALM`/`STORM_m` 27-cell map, 6 seeds/cell) analyses were designed post hoc and are strictly descriptive and non-gating.

## 6. Sequential Follow-On Confirmatory Stages (Stages 3 & 4 — Frozen Before Execution)
- **Stage 3 (Warm Start at $N_0 = 256$, $R_{\max} = 30$):**
  - Fresh disjoint confirmatory seeds: `20276101..20276116` (`R1`), `20276201..20276216` (`R2`), `20276301..20276316` (`R3`), `20276401..20276416` (`R4`); 64 seeds, 2,944 runs, 612,352 exactness checks.
  - Arms: static `S00..S30` + 15 warm-started arms (`{A1W, A2W, A3W, A4W, ALW} × {0, 5, 25}`) initialized at $r_0 = r^\star_{\mathrm{cal}}[R][\mu]$ from Stage 1b ($r_0 \le r_{\max}$ verified 12/12). Unshaped warm arms select $k + r_0$ with 0 initial `policy_ops`; `A4W` shapes its initial build with $r_t = r_0$.
  - Identical single Holm $m=15$ / Berger IUT gating and $B = 10{,}000$ studentized bootstrap rules (`receipts/stage3/`).
- **Stage 4 ($4\times$ Bank Size $N_0 = 1024$ + Warm Start + Unclipped $R_{\max} = 127$):**
  - Fixed per-version event counts (bank size alone scales $4\times$); pre-registered `CLIP` and feasibility stop rules (confirmation halted if any $r^\star_{\mathrm{cal}} = 127$, $r_{\max} = 127$, or $r^\star_{\mathrm{cal}} > r_{\max}$).
  - **Stage 4a Calibration:** 64 fresh disjoint seeds `20277101..20277416`, 19 shards, 8,192 static runs ($r \in 0..127$), 1,703,936 checks; frozen in `receipts/stage4/stage4a_manifest.json` (0 clipped, 0 infeasible).
  - **Stage 4b Confirmation:** 64 fresh disjoint seeds `20278101..20278416`, 27 shards, 9,152 runs (128 static + 15 warm-started arms), 1,903,616 checks; identical Holm $m=15$ / Berger IUT / $B = 10{,}000$ rules (`receipts/stage4/stage4b_verdict.json`).

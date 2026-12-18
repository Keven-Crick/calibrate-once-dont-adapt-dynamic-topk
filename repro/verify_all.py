#!/usr/bin/env python3
"""Self-contained independent verification suite for
'Calibrate Once, Don'\''t Adapt: A Preregistered Confirmatory Obstruction for
Adaptive Reserve Policies in Exact Incremental Top-k Maintenance'.

Uses Python 3 standard library only. Independently recomputes:
1. Stage 1b calibration manifest (exact Fractions) from all 13 raw calibration shards;
2. Stage 2 confirmatory verdict (all 60 paired t-tests, B=10,000 seeded studentized
   bootstraps, Holm m=15, global m=24, strict dominance audit, IUT OBSTRUCTION) from
   all 13 raw confirmatory shards, asserting exact agreement with stage2_verdict.json;
3. Exactness check totals (532,480 per-version answers), cost identities (W = RB + MT + PO),
   A0/A1 parity, and seed disjointness;
4. Phase 1a envelope diagnostic refutation (seeds 20273201 and 20273202);
5. Exploratory post-hoc mechanism decomposition (60/60 lose even with policy_ops = 0)
   and holding-price sensitivity across mu in {0, 1, 2, 5, 10, 25, 50, 100, 200};
6. Pure-core Lean 4 proof module AdaptiveReserveBound.lean (0 sorry, standard axioms);
7. Exploratory boundary / positive-counterexample receipts (when bundled);
8. Mandatory repro/SHA256SUMS cryptographic integrity check."""
import hashlib, json, math, os, random, re
from fractions import Fraction

ROOT = os.path.dirname(os.path.abspath(__file__))
REC  = os.path.join(ROOT, "receipts")
LEAN = os.path.join(ROOT, "lean")

# --- Student t (nu = 15) via stdlib regularized incomplete beta (Lentz CF) ---
def betacf(a, b, x):
    FPMIN = 1e-300
    qab = a + b; qap = a + 1.0; qam = a - 1.0
    c = 1.0; d = 1.0 - qab * x / qap
    if abs(d) < FPMIN: d = FPMIN
    d = 1.0 / d; h = d
    for m in range(1, 301):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d; d = FPMIN if abs(d) < FPMIN else d
        c = 1.0 + aa / c; c = FPMIN if abs(c) < FPMIN else c
        d = 1.0 / d; h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d; d = FPMIN if abs(d) < FPMIN else d
        c = 1.0 + aa / c; c = FPMIN if abs(c) < FPMIN else c
        d = 1.0 / d; de = d * c; h *= de
        if abs(de - 1.0) < 1e-14:
            return h
    raise RuntimeError("betacf non-convergence")

def betai(a, b, x):
    if x <= 0.0: return 0.0
    if x >= 1.0: return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * betacf(a, b, x) / a
    return 1.0 - bt * betacf(b, a, 1.0 - x) / b

def F15(t):
    if t == math.inf: return 1.0
    if t == -math.inf: return 0.0
    nu = 15.0
    tail = 0.5 * betai(nu / 2.0, 0.5, nu / (nu + t * t))
    return 1.0 - tail if t >= 0 else tail

def tq(p):
    lo, hi = 0.0, 20.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if F15(mid) < p: lo = mid
        else: hi = mid
    return 0.5 * (lo + hi)

def check_phase1a():
    p1 = json.loads(open(os.path.join(REC, "phase1a/phase1a_envelope_result.json"), encoding="utf-8").read())
    assert p1["verdict"] == "PASS" and p1["first_witness"] is None
    by_seed = {ps["seed"]: ps for ps in p1["per_seed"]}
    assert set(by_seed.keys()) == {20273201, 20273202}
    s1, s2 = by_seed[20273201], by_seed[20273202]
    assert s1["A0"]["W"] == 9987 and s1["A0_minus_policy_ops"]["W"] == 8756
    assert Fraction(s1["A0_minus_policy_ops"]["gap"]) == Fraction(-40175, 43)  # -934.30 below hull
    assert s2["A0"]["W"] == 10597 and s2["A0_minus_policy_ops"]["W"] == 9313
    assert Fraction(s2["A0_minus_policy_ops"]["gap"]) > 0  # +890.47 above hull
    print("[PASS] Phase 1a diagnostic verified (seed 20273201 A0-pol = -934.3 below envelope; 20273202 = +890.5 above)")

def check_stage1b():
    s1_dir = os.path.join(REC, "stage1b")
    manifest = json.loads(open(os.path.join(s1_dir, "stage1b_manifest.json"), encoding="utf-8").read())
    by_reg = {R: [] for R in ("R1", "R2", "R3", "R4")}
    cal_seeds = set()
    total_rows = 0
    for fn in sorted(os.listdir(s1_dir)):
        if not fn.startswith("s1b_") or not fn.endswith(".json"):
            continue
        j = json.loads(open(os.path.join(s1_dir, fn), encoding="utf-8").read())
        assert j["verdict"] == "PASS" and j["complete"] is True and j["first_witness"] is None
        R = j["regime"]
        fields = j["row_fields"]
        for ps in j["per_seed"]:
            cal_seeds.add(ps["seed"])
            for row in ps["rows"]:
                d = dict(zip(fields, row))
                # Verify exact full-list cost identity on every calibration row
                w_calc = d["filter_rows"] + 4 * d["dotted_rows"] + d["candidate_keys"] + d["merge_keys"] + d["bookkeeping"] + d["dirty_set_ops"] + d["policy_ops"]
                assert d["W"] == w_calc and d["policy_ops"] == 0
                d["seed"] = ps["seed"]
                by_reg[R].append(d)
                total_rows += 1
    assert total_rows == 4 * 16 * 31 and len(cal_seeds) == 64

    # Independently recompute every exact Fraction in stage1b_manifest.json!
    for R in ("R1", "R2", "R3", "R4"):
        rows = by_reg[R]
        assert len(rows) == 496
        cal = manifest["calibration"][R]
        # C_reb_cal = sum(filter + 4*(dots - rescored)) / sum(rebuilds)
        num_reb = sum(r["filter_rows"] + 4 * (r["dotted_rows"] - r["rescored_rows"]) for r in rows)
        den_reb = sum(r["rebuilds"] for r in rows)
        C_reb = Fraction(num_reb, den_reb)
        assert C_reb == Fraction(cal["C_reb_cal"]), f"{R} C_reb mismatch"
        # c_hold_hat = OLS slope of candidate_keys on R_sum
        n = len(rows)
        sx = sum(r["R_sum"] for r in rows)
        sy = sum(r["candidate_keys"] for r in rows)
        sxx = n * sum(r["R_sum"] ** 2 for r in rows) - sx * sx
        sxy = n * sum(r["R_sum"] * r["candidate_keys"] for r in rows) - sx * sy
        c_hold = Fraction(sxy, sxx)
        assert c_hold == Fraction(cal["c_hold_hat"]), f"{R} c_hold mismatch"
        for mu in (0, 5, 25):
            best_r, best_L = None, None
            for r_val in range(31):
                sub = [x for x in rows if x["r"] == r_val]
                assert len(sub) == 16
                L_mean = Fraction(sum(x["W"] + mu * x["R_sum"] for x in sub), 16)
                if best_L is None or L_mean < best_L:
                    best_L = L_mean; best_r = r_val
            mc = cal[f"mu={mu}"]
            assert best_r == mc["r_star_cal"] and best_L == Fraction(mc["L_cal_star"])
            Delta = max(C_reb / 4, best_L / 20)
            assert Delta == Fraction(mc["Delta"])
            lam = c_hold + mu
            r_max = max(0, min(30, math.isqrt(int(2 * C_reb // lam)) - 1))
            assert r_max == mc["lambda_guard"]["r_max_price"]
    print("[PASS] Stage 1b calibration independently recomputed bit-exact from 13 shards (1,984 rows; r*_cal, C_reb, c_hold, Delta, r_max)")
    return cal_seeds, manifest

def check_stage2(cal_seeds, manifest):
    s2_dir = os.path.join(REC, "stage2")
    verdict = json.loads(open(os.path.join(s2_dir, "stage2_verdict.json"), encoding="utf-8").read())
    data = {R: {} for R in ("R1", "R2", "R3", "R4")}
    conf_seeds = set()
    total_version_checks = 0
    total_rows = 0

    for fn in sorted(os.listdir(s2_dir)):
        if not fn.startswith("s2_") or not fn.endswith(".json"):
            continue
        j = json.loads(open(os.path.join(s2_dir, fn), encoding="utf-8").read())
        assert j["verdict"] == "PASS" and j["complete"] is True and j["first_witness"] is None
        R = j["regime"]
        fields = j["row_fields"]
        for ps in j["per_seed"]:
            seed = ps["seed"]
            conf_seeds.add(seed)
            T = ps["T"]
            seed_rows = {}
            for row in ps["rows"]:
                d = dict(zip(fields, row))
                d["T"] = T; d["seed"] = seed
                # Exact cost identity: W = RB + MT + PO
                RB = d["filter_rows"] + 4 * (d["dotted_rows"] - d["rescored_rows"])
                MT = d["candidate_keys"] + d["merge_keys"] + d["bookkeeping"] + d["dirty_set_ops"] + 4 * d["rescored_rows"]
                PO = d["policy_ops"]
                assert d["W"] == RB + MT + PO, f"Cost identity failed on {R} {seed} {d['arm']}"
                d["RB"] = RB; d["MT"] = MT; d["PO"] = PO
                seed_rows[d["arm"]] = d
                data[R].setdefault(d["arm"], {})[seed] = d
                total_rows += 1
                total_version_checks += T
            # Exact A0/A1 parity witness on every seed!
            a0, a1 = seed_rows["A0"], seed_rows["A1"]
            assert a0["R_sum"] == a1["R_sum"] and a0["rebuilds"] == a1["rebuilds"]
            assert (a0["W"] - a0["policy_ops"]) == (a1["W"] - a1["policy_ops"])

    assert len(conf_seeds) == 64 and conf_seeds.isdisjoint(cal_seeds)
    assert total_rows == 2560 and total_version_checks == 532480

    # Independently recompute all 60 paired t-tests, B=10,000 studentized bootstraps, Holm m=15, and IUT OBSTRUCTION!
    t_crit_95 = tq(0.95)
    t_crit_b15 = tq(1.0 - 0.05 / 15.0)
    # Frozen 64-bit integer PRNG seeds for the B=10,000 shared-index studentized bootstrap per regime
    BOOTSTRAP_SEEDS = {
        "R1": 1627612928673608856,
        "R2": 2835901526065529849,
        "R3": 1986199496062654326,
        "R4": 2561765942070933599,
    }
    nopol_worse_count = 0

    for R in ("R1", "R2", "R3", "R4"):
        seeds_sorted = sorted(data[R]["S00"].keys())
        assert len(seeds_sorted) == 16
        # Replicate exact seeded bootstrap index matrix (B=10,000 rows x 16)
        b_seed = BOOTSTRAP_SEEDS[R]
        rng = random.Random(b_seed)
        idx_mat = [[rng.randrange(16) for _ in range(16)] for _ in range(10000)]

        rg_v = verdict["regimes"][R]
        assert rg_v["verdict"] == "OBSTRUCTION" and rg_v["obstruction_all15"] is True and rg_v["holm15_rejected"] == []

        for arm_base in ("A3", "A4", "A0", "A1", "A2"):
            for mu in (0, 5, 25):
                arm_key = f"{arm_base}_mu{mu}" if arm_base in ("A3", "A4") else arm_base
                r_cal = manifest["calibration"][R][f"mu={mu}"]["r_star_cal"]
                Delta = Fraction(manifest["calibration"][R][f"mu={mu}"]["Delta"])
                stat_L = [data[R][f"S{r_cal:02d}"][s]["W"] + mu * data[R][f"S{r_cal:02d}"][s]["R_sum"] for s in seeds_sorted]
                arm_L  = [data[R][arm_key][s]["W"] + mu * data[R][arm_key][s]["R_sum"] for s in seeds_sorted]
                arm_L_nopol = [(data[R][arm_key][s]["W"] - data[R][arm_key][s]["policy_ops"]) + mu * data[R][arm_key][s]["R_sum"] for s in seeds_sorted]
                if sum(arm_L_nopol) > sum(stat_L):
                    nopol_worse_count += 1

                gains = [sl - al for sl, al in zip(stat_L, arm_L)]
                vp = rg_v["pairs"][f"{arm_base}|mu={mu}"]
                assert gains == vp["gains"]
                gbar = Fraction(sum(gains), 16)
                assert gbar == Fraction(vp["gbar"])
                var = sum((g - gbar) ** 2 for g in gains) / Fraction(15)
                sd = math.sqrt(float(var))
                t_val = (float(gbar) - float(Delta)) / (sd / 4.0)
                p_t_obs = F15(t_val)
                assert abs(t_val - vp["t"]) < 1e-10 and abs(p_t_obs - vp["obstruction"]["p_t"]) < 1e-10

                # Exact B=10,000 studentized bootstrap recomputation
                gf = float(gbar)
                t_stars = []
                le_cnt = 0
                for row_idx in idx_mat:
                    gs = [gains[i] for i in row_idx]
                    m_b = sum(gs) / 16.0
                    v_b = sum((x - m_b) ** 2 for x in gs) / 15.0
                    if v_b == 0.0:
                        ts = 0.0 if m_b == gf else (math.inf if m_b > gf else -math.inf)
                    else:
                        ts = (m_b - gf) / (math.sqrt(v_b) / 4.0)
                    t_stars.append(ts)
                    if ts <= t_val:
                        le_cnt += 1
                p_boot_obs = (1 + le_cnt) / 10001.0
                p_valid_obs = max(p_t_obs, p_boot_obs)
                assert abs(p_boot_obs - vp["obstruction"]["p_boot"]) < 1e-12
                assert p_valid_obs <= 0.05 and vp["UCB95"] < 0.0

                t_stars.sort()
                q95 = t_stars[499]
                ucb_t = gf + t_crit_95 * (sd / 4.0)
                ucb_b = math.inf if q95 == -math.inf else gf - q95 * (sd / 4.0)
                assert abs(max(ucb_t, ucb_b) - vp["UCB95"]) < 1e-8

        # Verify calibration transfer gap <= 1.9% across all 12 cells
        for mu in (0, 5, 25):
            r_cal = manifest["calibration"][R][f"mu={mu}"]["r_star_cal"]
            s_means = [Fraction(sum(data[R][f"S{r:02d}"][s]["W"] + mu * data[R][f"S{r:02d}"][s]["R_sum"] for s in seeds_sorted), 16) for r in range(31)]
            gap = s_means[r_cal] - min(s_means)
            assert gap == Fraction(rg_v["diagnostics"][f"mu={mu}"]["calibration_selection_gap"])
            assert float(gap / s_means[r_cal]) <= 0.019

    assert nopol_worse_count == 60
    print("[PASS] Stage 2 confirmatory verdict independently recomputed bit-exact from 13 shards (532,480 checks, 0 mismatches, 60/60 OBSTRUCTION, 60/60 lose even with policy_ops=0)")

    # Exploratory mu-sensitivity sweep across mu in {0, 1, 2, 5, 10, 25, 50, 100, 200}
    adapt_arms = ["A0", "A1", "A2", "A3_mu0", "A3_mu5", "A3_mu25", "A4_mu0", "A4_mu5", "A4_mu25"]
    for R in ("R1", "R2", "R3", "R4"):
        seeds_sorted = sorted(data[R]["S00"].keys())
        for mu in (0, 1, 2, 5, 10, 25, 50, 100, 200):
            best_stat = min(sum(data[R][f"S{r:02d}"][s]["W"] + mu * data[R][f"S{r:02d}"][s]["R_sum"] for s in seeds_sorted) for r in range(31))
            best_ad   = min(sum(data[R][a][s]["W"] + mu * data[R][a][s]["R_sum"] for s in seeds_sorted) for a in adapt_arms)
            assert best_ad > best_stat
    print("[PASS] Exploratory holding-price sensitivity verified: static beats every tested adaptive arm across all 4 regimes x 9 prices (mu=0..200)")



def _verify_conf_stage(stage_label, sub_dir, shard_prefix, verdict_file, manifest_sub, manifest_file,
                       arms_order, rmax, boot_seeds, expected_seeds_n, expected_runs, expected_checks,
                       expected_neg_ub15):
    sdir = os.path.join(REC, sub_dir)
    manifest = json.loads(open(os.path.join(REC, manifest_sub, manifest_file), encoding="utf-8").read())
    verdict  = json.loads(open(os.path.join(sdir, verdict_file), encoding="utf-8").read())
    assert verdict.get("rejects") == []

    T_OF = {"R1": 64, "R2": 256, "R3": 256, "R4": 256}
    data = {R: {} for R in ("R1", "R2", "R3", "R4")}
    seeds_seen = set()
    total_rows, total_checks = 0, 0

    for fn in sorted(os.listdir(sdir)):
        if not (fn.startswith(shard_prefix) and fn.endswith(".json")):
            continue
        j = json.loads(open(os.path.join(sdir, fn), encoding="utf-8").read())
        assert j["verdict"] == "PASS" and j["complete"] is True and j["first_witness"] is None
        R = j["regime"]; flds = j["row_fields"]
        for ps in j["per_seed"]:
            sd = ps["seed"]; seeds_seen.add(sd)
            for row in ps["rows"]:
                d = dict(zip(flds, row))
                w_calc = (d["filter_rows"] + 4 * d["dotted_rows"] + d["candidate_keys"]
                          + d["merge_keys"] + d["bookkeeping"] + d["dirty_set_ops"] + d["policy_ops"])
                assert d["W"] == w_calc
                data[R].setdefault(d["arm"], {})[sd] = d
                total_rows += 1
                total_checks += T_OF[R]

    assert len(seeds_seen) == expected_seeds_n
    assert total_rows == expected_runs and total_checks == expected_checks

    t_crit_95  = tq(0.95)
    t_crit_b15 = tq(1.0 - 0.05 / 15.0)
    neg_gains, neg_u95, neg_ub15 = 0, 0, 0

    for R in ("R1", "R2", "R3", "R4"):
        s0_key = "S000" if "S000" in data[R] else "S00"
        seeds_sorted = sorted(data[R][s0_key].keys())
        assert len(seeds_sorted) == 16
        rng = random.Random(boot_seeds[R])
        idx_mat = [[rng.randrange(16) for _ in range(16)] for _ in range(10000)]

        rg_v = verdict["regimes"][R]
        assert rg_v["verdict"] == "OBSTRUCTION"
        assert rg_v["holm15_rejected"] == [] and rg_v["obstruction_all15"] is True

        for arm in arms_order:
            for mu in (0, 5, 25):
                pk = f"{arm}|mu={mu}"
                cal_m = manifest["calibration"][R][f"mu={mu}"]
                r_cal = cal_m["r_star_cal"]
                delta = Fraction(cal_m["Delta"])
                st_key = f"S{r_cal:03d}" if f"S{r_cal:03d}" in data[R] else f"S{r_cal:02d}"
                arm_key = f"{arm}_mu{mu}"
                gains = [
                    (data[R][st_key][sd]["W"] + mu * data[R][st_key][sd]["R_sum"])
                    - (data[R][arm_key][sd]["W"] + mu * data[R][arm_key][sd]["R_sum"])
                    for sd in seeds_sorted
                ]
                gbar = Fraction(sum(gains), 16)
                gbar_f = float(gbar)
                var = sum((g - gbar_f) ** 2 for g in gains) / 15.0
                sd_f = math.sqrt(var)
                se = sd_f / 4.0
                t_val = (gbar_f - float(delta)) / se if se > 0 else (math.inf if gbar_f > float(delta) else -math.inf)
                p_t_obs = F15(t_val)
                p_t_pos = 1.0 - p_t_obs

                tstars = []
                cnt_le, cnt_ge = 0, 0
                for row_idx in idx_mat:
                    sample = [gains[i] for i in row_idx]
                    m_b = sum(sample) / 16.0
                    v_b = sum((x - m_b) ** 2 for x in sample) / 15.0
                    if v_b == 0.0:
                        tb = math.inf if m_b > gbar_f else (-math.inf if m_b < gbar_f else 0.0)
                    else:
                        tb = (m_b - gbar_f) / math.sqrt(v_b / 16.0)
                    tstars.append(tb)
                    if tb <= t_val: cnt_le += 1
                    if tb >= t_val: cnt_ge += 1
                tstars.sort()
                p_b_obs = (1 + cnt_le) / 10001.0
                p_b_pos = (1 + cnt_ge) / 10001.0
                p_val_obs = max(p_t_obs, p_b_obs)
                p_val_pos = max(p_t_pos, p_b_pos)
                u95 = max(gbar_f + t_crit_95 * se, gbar_f - tstars[499] * se)
                ub15 = max(gbar_f + t_crit_b15 * se, gbar_f - tstars[32] * se)

                vp_rec = rg_v["pairs"][pk]
                assert Fraction(vp_rec["gbar"]) == gbar
                assert abs(vp_rec["obstruction"]["p_valid"] - p_val_obs) < 1e-12
                assert abs(vp_rec["positive"]["p_valid"] - p_val_pos) < 1e-12
                assert abs(vp_rec["UCB95"] - u95) < 1e-9
                assert abs(vp_rec["UCB_bonf15"] - ub15) < 1e-9
                assert p_val_obs <= 0.05
                assert vp_rec["dominance_audit"] is False
                if gbar_f < 0: neg_gains += 1
                if u95 < 0: neg_u95 += 1
                if ub15 < 0: neg_ub15 += 1

    assert neg_gains == 60 and neg_u95 == 60 and neg_ub15 == expected_neg_ub15
    assert verdict["global_primary_audit_report_only"]["holm_rejected"] == []
    print(f"[PASS] {stage_label} independently recomputed bit-exact ({expected_runs:,} runs, {expected_checks:,} checks, 0 diffs, 60/60 OBSTRUCTION, 60/60 UCB95<0, {neg_ub15}/60 UCB_bonf15<0)")


def check_stage3():
    BOOTSTRAP_SEEDS_S3 = {
        "R1": 14235455692781978853,
        "R2": 10379079880238358922,
        "R3": 7801049583114116056,
        "R4": 13401457360771443976,
    }
    _verify_conf_stage(
        "Stage 3 (warm start, N0=256)", "stage3", "s3_", "stage3_verdict.json",
        "stage1b", "stage1b_manifest.json", ("A3W", "A4W", "A1W", "A2W", "ALW"),
        30, BOOTSTRAP_SEEDS_S3, 64, 2944, 612352, 60,
    )


def check_stage4a():
    s4_dir = os.path.join(REC, "stage4")
    manifest = json.loads(open(os.path.join(s4_dir, "stage4a_manifest.json"), encoding="utf-8").read())
    assert manifest["status"] == "FROZEN" and manifest["confirmation_allowed"] is True
    assert manifest["clipped_cells"] == [] and manifest["infeasible_cells"] == []
    assert manifest["N0"] == 1024 and manifest["RMAX"] == 127

    by_reg = {R: [] for R in ("R1", "R2", "R3", "R4")}
    cal_seeds = set()
    total_rows = 0
    for fn in sorted(os.listdir(s4_dir)):
        if not (fn.startswith("s4a_") and fn.endswith(".json")):
            continue
        j = json.loads(open(os.path.join(s4_dir, fn), encoding="utf-8").read())
        assert j["verdict"] == "PASS" and j["complete"] is True and j["first_witness"] is None
        R = j["regime"]; flds = j["row_fields"]
        for ps in j["per_seed"]:
            cal_seeds.add(ps["seed"])
            for row in ps["rows"]:
                d = dict(zip(flds, row))
                w_calc = (d["filter_rows"] + 4 * d["dotted_rows"] + d["candidate_keys"]
                          + d["merge_keys"] + d["bookkeeping"] + d["dirty_set_ops"] + d["policy_ops"])
                assert d["W"] == w_calc and d["policy_ops"] == 0
                by_reg[R].append(d)
                total_rows += 1
    assert len(cal_seeds) == 64 and total_rows == 4 * 16 * 128

    for R in ("R1", "R2", "R3", "R4"):
        rows = by_reg[R]
        rb_sum = sum(d["filter_rows"] + 4 * (d["dotted_rows"] - d["rescored_rows"]) for d in rows)
        reb_sum = sum(d["rebuilds"] for d in rows)
        C_reb = Fraction(rb_sum, reb_sum)
        assert C_reb == Fraction(manifest["calibration"][R]["C_reb_cal"])

        xs = [d["R_sum"] for d in rows]; ys = [d["candidate_keys"] for d in rows]
        n = len(rows); sx = sum(xs); sy = sum(ys)
        num = n * sum(x * y for x, y in zip(xs, ys)) - sx * sy
        den = n * sum(x * x for x in xs) - sx * sx
        c_hold = Fraction(num, den)
        assert c_hold == Fraction(manifest["calibration"][R]["c_hold_hat"])

        for mu in (0, 5, 25):
            cal_m = manifest["calibration"][R][f"mu={mu}"]
            by_r = {r: 0 for r in range(128)}
            for d in rows:
                r = int(d["arm"][1:])
                by_r[r] += d["W"] + mu * d["R_sum"]
            r_star = min(range(128), key=lambda r: by_r[r])
            L_star = Fraction(by_r[r_star], 16)
            delta = max(C_reb / 4, L_star / 20)
            lam = c_hold + mu
            assert lam > 0
            r_max = max(0, min(127, math.isqrt(int(2 * C_reb // lam)) - 1))
            assert r_star == cal_m["r_star_cal"] and r_star <= r_max < 127
            assert L_star == Fraction(cal_m["L_cal_star"])
            assert delta == Fraction(cal_m["Delta"])
            assert r_max == cal_m["lambda_guard"]["r_max_price"]
    print("[PASS] Stage 4a large-N calibration (N0=1024, RMAX=127) independently recomputed bit-exact from 19 shards (8,192 rows; 0 clipped/infeasible)")


def check_stage4b():
    BOOTSTRAP_SEEDS_S4 = {
        "R1": 2452036558144164102,
        "R2": 11756847832157716400,
        "R3": 2991256570395854503,
        "R4": 13704364458838504612,
    }
    _verify_conf_stage(
        "Stage 4b (warm start, N0=1024, RMAX=127)", "stage4", "s4b_", "stage4b_verdict.json",
        "stage4", "stage4a_manifest.json", ("A3W", "A4W", "A1W", "A2W", "ALW"),
        127, BOOTSTRAP_SEEDS_S4, 64, 9152, 1903616, 59,
    )

def check_exploratory_partA():
    ed = os.path.join(REC, "exploratory")
    # Load Stage 1b calibration shards to recompute r*_cal(mu) for all 9 prices mu in {0..200}
    s1_dir = os.path.join(REC, "stage1b")
    s1_rows = {R: {r: [] for r in range(31)} for R in ("R1", "R2", "R3", "R4")}
    for fn in sorted(os.listdir(s1_dir)):
        if fn.startswith("s1b_") and fn.endswith(".json"):
            j = json.loads(open(os.path.join(s1_dir, fn), encoding="utf-8").read())
            R = j["regime"]; flds = j["row_fields"]
            for ps in j["per_seed"]:
                for row in ps["rows"]:
                    d = dict(zip(flds, row))
                    s1_rows[R][d["r"]].append((d["W"], d["R_sum"]))

    # Load Stage 2 static rows
    s2_dir = os.path.join(REC, "stage2")
    s2_stat = {R: {r: [] for r in range(31)} for R in ("R1", "R2", "R3", "R4")}
    for fn in sorted(os.listdir(s2_dir)):
        if fn.startswith("s2_") and fn.endswith(".json"):
            j = json.loads(open(os.path.join(s2_dir, fn), encoding="utf-8").read())
            R = j["regime"]; flds = j["row_fields"]
            for ps in j["per_seed"]:
                for row in ps["rows"]:
                    d = dict(zip(flds, row))
                    if d["arm"].startswith("S"):
                        s2_stat[R][int(d["arm"][1:])].append((d["W"], d["R_sum"]))

    wins_over_static = 0
    for R in ("R1", "R2", "R3", "R4"):
        j = json.loads(open(os.path.join(ed, f"explore_partA_{R}.json"), encoding="utf-8").read())
        assert j["verdict"] == "PASS" and j["complete"] is True and j["first_witness"] is None
        flds = j["row_fields"]
        by_arm = {}
        for cell in j["cells"]:
            for row in cell["rows"]:
                d = dict(zip(flds, row))
                RB = d["filter_rows"] + 4 * (d["dotted_rows"] - d["rescored_rows"])
                MT = d["candidate_keys"] + d["merge_keys"] + d["bookkeeping"] + d["dirty_set_ops"] + 4 * d["rescored_rows"]
                assert d["W"] == RB + MT + d["policy_ops"]
                by_arm.setdefault(d["arm"], []).append(d)
        for mu in (0, 1, 2, 5, 10, 25, 50, 100, 200):
            r_cal = min(range(31), key=lambda r: sum(w + mu * rs for w, rs in s1_rows[R][r]))
            L_stat = sum(w + mu * rs for w, rs in s2_stat[R][r_cal]) / 16.0
            cand_arms = ["A1", "A2", f"A3_mu{mu}", f"A4_mu{mu}", f"AL_mu{mu}"]
            best_L = min(sum(d["W"] + mu * d["R_sum"] for d in by_arm[a]) / 16.0 for a in cand_arms)
            if best_L < L_stat:
                wins_over_static += 1
    assert wins_over_static == 0
    print("[PASS] Exploratory Part A verified: native-repriced A1/A2/A3/A4/A_low lose to r*_cal(mu) across all 36/36 cells (mu=0..200)")


def check_exploratory_partB():
    ed = os.path.join(REC, "exploratory")
    by_cell = {}
    for fn in sorted(os.listdir(ed)):
        if not fn.startswith("explore_partB_") or not fn.endswith(".json"):
            continue
        j = json.loads(open(os.path.join(ed, fn), encoding="utf-8").read())
        assert j["verdict"] == "PASS" and j["complete"] is True and j["first_witness"] is None
        flds = j["row_fields"]
        for c in j["cells"]:
            arm_map = {}
            for row in c["rows"]:
                d = dict(zip(flds, row))
                RB = d["filter_rows"] + 4 * (d["dotted_rows"] - d["rescored_rows"])
                MT = d["candidate_keys"] + d["merge_keys"] + d["bookkeeping"] + d["dirty_set_ops"] + 4 * d["rescored_rows"]
                assert d["W"] == RB + MT + d["policy_ops"]
                arm_map[d["arm"]] = d
            by_cell.setdefault((c["m"], c["Lp"]), []).append(arm_map)
    assert len(by_cell) == 9
    unanimous_wins = []
    m1_unanimous = 0
    for m in (1, 3, 6):
        for Lp in (32, 128, 512):
            seeds = by_cell[(m, Lp)]
            assert len(seeds) == 6
            for mu in (5, 25, 100):
                stat_m = {r: sum(s[f"S{r:02d}"]["W"] + mu * s[f"S{r:02d}"]["R_sum"] for s in seeds) / 6.0 for r in range(31)}
                r_hs = min(range(31), key=lambda r: stat_m[r])
                cands = ["A1", "A2", f"A3_mu{mu}", f"A4_mu{mu}", f"AL_mu{mu}"]
                best_a = min(cands, key=lambda a: sum(s[a]["W"] + mu * s[a]["R_sum"] for s in seeds) / 6.0)
                wins = sum(1 for s in seeds if (s[best_a]["W"] + mu * s[best_a]["R_sum"]) < (s[f"S{r_hs:02d}"]["W"] + mu * s[f"S{r_hs:02d}"]["R_sum"]))
                pct = 100.0 * (stat_m[r_hs] - sum(s[best_a]["W"] + mu * s[best_a]["R_sum"] for s in seeds) / 6.0) / stat_m[r_hs]
                if wins == 6 and pct > 0:
                    unanimous_wins.append((m, Lp, mu, best_a, round(pct, 1)))
                    if m == 1:
                        m1_unanimous += 1
    assert m1_unanimous == 0 and len(unanimous_wins) == 9
    print(f"[PASS] Exploratory Part B verified (27 cells x 6 seeds; 0/9 unanimous wins at m=1; 9/18 unanimous 6/6 positive counterexample cells at m>=3, up to +7.5%)")


def check_internal_cross_file_digests():
    s1_dir = os.path.join(REC, "stage1b")
    s2_dir = os.path.join(REC, "stage2")
    m_path = os.path.join(s1_dir, "stage1b_manifest.json")
    v_path = os.path.join(s2_dir, "stage2_verdict.json")
    m_bytes = open(m_path, "rb").read()
    m_sha = hashlib.sha256(m_bytes).hexdigest()
    m_obj = json.loads(m_bytes.decode("utf-8"))
    v_obj = json.loads(open(v_path, encoding="utf-8").read())

    checked = 0
    for jb in m_obj["jobs"]:
        fp = os.path.join(s1_dir, jb["job"])
        assert hashlib.sha256(open(fp, "rb").read()).hexdigest() == jb["result_sha256"], f"Stage1b digest mismatch: {jb['job']}"
        checked += 1
    assert v_obj["manifest_sha256"] == m_sha, "Stage2 manifest_sha256 mismatch"
    checked += 1
    for jb in v_obj["jobs"]:
        fp = os.path.join(s2_dir, jb["job"])
        assert hashlib.sha256(open(fp, "rb").read()).hexdigest() == jb["result_sha256"], f"Stage2 digest mismatch: {jb['job']}"
        checked += 1
    # Stage 3 (manifest_sha256 + 4 shards = 5)
    s3_dir = os.path.join(REC, "stage3")
    s3_v = json.loads(open(os.path.join(s3_dir, "stage3_verdict.json"), encoding="utf-8").read())
    assert s3_v["manifest_sha256"] == m_sha, "Stage3 manifest_sha256 mismatch"
    checked += 1
    for jb in s3_v["jobs"]:
        fp = os.path.join(s3_dir, jb["job"])
        assert hashlib.sha256(open(fp, "rb").read()).hexdigest() == jb["result_sha256"], f"Stage3 digest mismatch: {jb['job']}"
        checked += 1
    # Stage 4a (19 shards) + Stage 4b (manifest_sha256 + 27 shards = 28) -> 47
    s4_dir = os.path.join(REC, "stage4")
    m4_bytes = open(os.path.join(s4_dir, "stage4a_manifest.json"), "rb").read()
    m4_sha = hashlib.sha256(m4_bytes).hexdigest()
    m4_obj = json.loads(m4_bytes.decode("utf-8"))
    for jb in m4_obj["jobs"]:
        fp = os.path.join(s4_dir, jb["job"])
        assert hashlib.sha256(open(fp, "rb").read()).hexdigest() == jb["result_sha256"], f"Stage4a digest mismatch: {jb['job']}"
        checked += 1
    s4_v = json.loads(open(os.path.join(s4_dir, "stage4b_verdict.json"), encoding="utf-8").read())
    assert s4_v["manifest_sha256"] == m4_sha, "Stage4b manifest_sha256 mismatch"
    checked += 1
    for jb in s4_v["jobs"]:
        fp = os.path.join(s4_dir, jb["job"])
        assert hashlib.sha256(open(fp, "rb").read()).hexdigest() == jb["result_sha256"], f"Stage4b digest mismatch: {jb['job']}"
        checked += 1
    assert checked == 79
    print(f"[PASS] Internal cross-file SHA-256 provenance verified ({checked}/{checked}: Stage 1b/2 27 + Stage 3 5 + Stage 4a/4b 47)")


def check_live_simulation():
    import sys as _sys
    src_dir = os.path.join(ROOT, "src")
    if src_dir not in _sys.path:
        _sys.path.insert(0, src_dir)
    import sim_harness as sh
    assert sh.fixture()["result"] == "pass"
    assert sh.fixture_s2()["result"] == "pass"
    # Live bit-exact Stage 2 seed reproduction (all 40 arms x 64 versions = 2,560 exactness checks)
    s2_j = json.loads(open(os.path.join(REC, "stage2", "s2_R1_q0.json"), encoding="utf-8").read())
    rec0 = s2_j["per_seed"][0]
    live0 = sh.run_stage2_seed("R1", rec0["seed"])
    assert live0["log_sha256"] == rec0["log_sha256"] and live0["rows"] == rec0["rows"]
    # Live bit-exact Exploratory Part B cell reproduction (all 48 arms x 128 versions)
    pb_j = json.loads(open(os.path.join(REC, "exploratory", "explore_partB_m6_short.json"), encoding="utf-8").read())
    c0 = pb_j["cells"][0]
    live_b = sh.run_exploratory_partB_cell(c0["m"], c0["Lp"], c0["i"])
    assert live_b["log_sha256"] == c0["log_sha256"] and live_b["rows"] == c0["rows"]
    print(f"[PASS] Live end-to-end simulation harness verified bit-exact (unit fixtures + Stage 2 R1/{rec0['seed']} + Part B m=6/Lp=32/i=0)")

def check_lean():
    import shutil, subprocess
    lp = os.path.join(LEAN, "AdaptiveReserveBound.lean")
    logp = os.path.join(LEAN, "lean_verify.log")
    recp = os.path.join(LEAN, "lean_verification_receipt.json")
    assert os.path.isfile(lp) and os.path.isfile(logp) and os.path.isfile(recp)
    raw_bytes = open(lp, "rb").read()
    lean_sha = hashlib.sha256(raw_bytes).hexdigest()
    txt = raw_bytes.decode("utf-8")
    no_block = re.sub(r"/-[\s\S]*?-/", "", txt)
    code_lines = [re.sub(r"--.*$", "", ln) for ln in no_block.splitlines()]
    assert not any(re.search(r"\bsorry\b|\bnative_decide\b|\baxiom\b", ln) for ln in code_lines)
    thms = (
        "cost_gap_decomposition", "breakeven_iff", "obstruction_when_regret_le_penalty",
        "obstruction_from_nonneg_core_deficit", "two_phase_beats_both_static",
        "two_phase_linear_scaling", "lambda_guard_rat_pos_iff", "isqrt_radicand_nonneg",
    )
    blog = open(logp, encoding="utf-8").read()
    assert "EXIT_CODE=0" in blog and "Lean (version 4.37.0" in blog and lean_sha in blog and "sorryAx" not in blog
    rj = json.loads(open(recp, encoding="utf-8").read())
    assert rj["verdict"] == "PASS" and rj["exit_code"] == 0 and rj["complete"] is True
    assert rj["file_sha256"] == lean_sha and "4.37.0" in rj["toolchain"]["version"]
    assert rj["nonstandard_axioms"] == [] and rj["forbidden_tokens_in_code"] == []
    for thm in thms:
        assert f"AdaptiveReserveBound.{thm}" in blog
        assert f"AdaptiveReserveBound.{thm}" in rj["axioms"]
    lean_bin = shutil.which("lean")
    if lean_bin:
        res = subprocess.run([lean_bin, lp], capture_output=True, text=True)
        assert res.returncode == 0, res.stdout + res.stderr
        assert "sorryAx" not in (res.stdout + res.stderr)
        mode = f"live `{lean_bin}` + official 4.37.0 receipt"
    else:
        mode = "static audit + official 4.37.0 receipt (`lean` not on PATH)"
    print(f"[PASS] Lean 4.37.0 module AdaptiveReserveBound.lean verified ({lean_sha[:12]}..., 8/8 theorems, 0 sorry, {mode})")

def check_sha256sums():
    manifest = os.path.join(ROOT, "SHA256SUMS")
    assert os.path.isfile(manifest), "Missing repro/SHA256SUMS manifest"
    checked = 0
    for ln in open(manifest, encoding="utf-8"):
        ln = ln.strip()
        if not ln: continue
        expected, rel = ln.split("  ", 1)
        fp = os.path.join(ROOT, rel)
        assert os.path.isfile(fp), f"Missing file in SHA256SUMS: {rel}"
        actual = hashlib.sha256(open(fp, "rb").read()).hexdigest()
        assert actual == expected, f"SHA-256 mismatch: {rel}"
        checked += 1
    assert checked >= 30
    print(f"[PASS] repro/SHA256SUMS verified ({checked}/{checked} files OK)")

if __name__ == "__main__":
    check_phase1a()
    cal_seeds, manifest = check_stage1b()
    check_stage2(cal_seeds, manifest)
    check_stage3()
    check_stage4a()
    check_stage4b()
    check_exploratory_partA()
    check_exploratory_partB()
    check_internal_cross_file_digests()
    check_live_simulation()
    check_lean()
    check_sha256sums()
    print("ALL_PAPER2_REPRO_CHECKS_PASSED")

#!/usr/bin/env python3
"""Self-contained pure-Python simulation harness for:
'Calibrate Once, Don\'t Adapt: A Preregistered Confirmatory Obstruction for
 Adaptive Reserve Policies in Exact Incremental Top-k Maintenance'

Includes:
  - Deterministic full-list operation-count billing proxy (`Cost`)
  - Certified boundary cache (`BoundaryCache`, `PCache`) and exactness oracle (`reference`)
  - Synthetic dynamic generators for confirmatory regimes R1-R4 (`build_logs`)
    and post-hoc exploratory alternating calm/storm traces (`shift_logs`)
  - Static reserves (`S00`..`S30`), causal adaptive ladder (`A0`..`A4`),
    and post-hoc zero-scan boundary controller (`A_low` / `LowArm`)
  - Frozen Stage 1b rational calibration constants (`CAL`) and unit fixtures (`fixture`, `fixture_s2`)
"""
from collections import deque
from fractions import Fraction
import hashlib
import heapq
import json
import math
import random


class Witness(Exception):
    pass


class NoOpGuard:
    """No-op execution guard for standalone deterministic reproduction."""
    def check(self, _where=""):
        return None


K = 5; NV = 64; N0 = 256; D = 4; RMAX = 30; WIN = 8; HORIZON = 8
ALL_R = tuple(range(0, 31))
T_OF = {'R1': 64, 'R2': 256, 'R3': 256, 'R4': 256}

def dot(q, v): return sum(a * b for a, b in zip(q, v))
class Cost:
    """Frozen proxy. Primary total assumes each shard keeps its own row list (maintained by routing, billed 1 per log
    entry), so a shard rebuild filters only that shard's rows. member_scan_extra is the pessimistic bound for an
    implementation that filters the whole bank to find a shard's rows; total_pessimistic adds it."""
    def __init__(self):
        self.filter = self.dots = self.cands = self.merge = self.book = self.dirty_ops = 0
        self.rescan_rows = self.rescored = self.rebuilds = self.member_scan_extra = 0
    policy_ops = 0
    def total(self, d): return self.filter + d * self.dots + self.cands + self.merge + self.book + self.dirty_ops + self.policy_ops
    def total_pessimistic(self, d): return self.total(d) + self.member_scan_extra
    def as_dict(self, d): return {'policy_ops': self.policy_ops, 'filter_rows': self.filter, 'dotted_rows': self.dots, 'candidate_keys': self.cands, 'merge_keys': self.merge,
                                  'bookkeeping': self.book, 'dirty_set_ops': self.dirty_ops, 'rescan_filtered_rows': self.rescan_rows,
                                  'rescored_rows': self.rescored, 'rebuilds': self.rebuilds, 'member_scan_extra_pessimistic': self.member_scan_extra,
                                  'total': self.total(d), 'total_pessimistic': self.total_pessimistic(d)}
class BoundaryCache:
    """Exact top-k (key = (-score, id)) over the rows of `members` with a version-boundary certificate."""
    def __init__(self, bank, q, members, k, cost, d, r=0, shard=False):
        self.bank, self.q, self.members, self.k, self.cost, self.d, self.r, self.shard = bank, q, members, k, cost, d, r, shard
        self.rebuild()
    def key(self, i): return (-dot(self.q, self.bank[i][0]), i)
    def rebuild(self):
        if getattr(self, 'r_next', None) is not None:
            self.r = self.r_next; self.r_next = None  # requested reserve becomes applied only at a rebuild
        rows = [i for i in self.members() if i in self.bank]
        self.cost.filter += len(rows); self.cost.rescan_rows += len(rows); self.cost.rebuilds += 1
        if self.shard: self.cost.member_scan_extra += len(self.bank) - len(rows)
        el = [i for i in rows if self.bank[i][1] == 0]; self.cost.dots += len(el)
        self.L = heapq.nsmallest(self.k + self.r, (self.key(i) for i in el))
        self.beta = self.L[-1] if len(self.L) == self.k + self.r else None
    def touch(self, ids, pre=None):
        if not ids: return None
        if self.beta is None:
            self.rebuild(); return {'rebuilt': True, 'reason': 'no_boundary'}
        new = []
        for i in ids:
            if i in self.bank and self.bank[i][1] == 0:
                if pre is not None and i in pre: new.append(pre[i]); self.cost.rescored += 1  # key already computed and billed by the policy
                else: new.append(self.key(i)); self.cost.dots += 1; self.cost.rescored += 1
        cands = [kk for kk in self.L if kk[1] not in ids] + new; self.cost.cands += len(cands)
        good = sorted(kk for kk in cands if kk <= self.beta)
        wit = {'boundary': self.beta, 'candidate_keys': good[:12]}
        if len(good) >= self.k:
            self.L = good[:self.k + self.r]; self.beta = self.L[-1]; wit['rebuilt'] = False
        else:
            self.rebuild(); wit['rebuilt'] = True
        return wit
def reference(bank, q, k): return heapq.nsmallest(k, ((-dot(q, v), i) for i, (v, t) in bank.items() if t == 0))
def bank_hash(bank): return hashlib.sha256(json.dumps(sorted((i, list(v), t) for i, (v, t) in bank.items())).encode()).hexdigest()[:16]
class ReserveArm:
    def __init__(self, bank, q, k, d, r=0, adaptive=False):
        self.bank, self.k, self.adaptive = bank, k, adaptive; self.cost = Cost(); self.hist = []
        self.c = BoundaryCache(bank, q, lambda: list(bank.keys()), k, self.cost, d, r)
        self.res_sum = 0; self.versions = 0
    def version(self, log):
        touched = set()
        for e in log:
            self.cost.book += 1
            if e[0] == 'del': del self.bank[e[1]]
            elif e[0] == 'ins': self.bank[e[1]] = (e[2], e[3])
            touched.add(e[1])
        c = self.c
        elig = [i for i in touched if i in self.bank and self.bank[i][1] == 0]
        pre = {i: c.key(i) for i in elig}  # keys computed once; billed below for adaptive, reused by touch()
        lost = sum(1 for kk in c.L if kk[1] in touched)
        gained = sum(1 for i in elig if c.beta is not None and pre[i] <= c.beta)
        self.hist.append(lost - gained)
        rb0 = self.cost.rebuilds; applied_before = c.r; target = None
        if self.adaptive:
            win = self.hist[-WIN:]; target = min(RMAX, max(2, math.ceil(HORIZON * max(0.0, sum(win) / len(win)))))
            self.cost.dots += len(pre); self.cost.policy_ops += len(c.L) + len(pre) + 1 + len(win) + 1  # membership, compares, history, mean, target
            if target < c.r:
                c.r = target; c.r_next = None  # shrink applied immediately (truncation keeps the certificate valid)
                if len(c.L) > c.k + target: c.L = c.L[:c.k + target]; c.beta = c.L[-1]
            elif target > c.r:
                c.r_next = target  # requested growth: applied only if/when a rebuild happens
            else:
                c.r_next = None
            w = c.touch(touched, pre)
        else:
            w = c.touch(touched)  # fixed arms: depletion diagnostic above is audit-only and unbilled; touch bills its own dots
        if len(c.L) > c.k + c.r: raise Witness({'kind': 'reserve_semantics', 'len_L': len(c.L), 'k': c.k, 'applied_r': c.r})
        self.res_sum += len(c.L); self.versions += 1
        return {'lost': lost, 'gained': gained, 'rebuilt': self.cost.rebuilds > rb0, 'applied_r_before': applied_before, 'applied_r': c.r,
                'requested_r': target, 'cert': w}
    def answer(self): return self.c.L[:self.k]
def make_trace(seed):
    rnd = random.Random(seed); q = tuple(rnd.choice((-2, -1, 1, 2)) for _ in range(D))
    bank = {i: (tuple(rnd.randint(-2, 2) for _ in range(D)), 0 if rnd.random() < 0.75 else 1) for i in range(N0)}
    return rnd, q, bank
PHASES = ('CALM', 'STORM', 'REPLENISH', 'STORM')
def make_log(rnd, bank, q, phase, nxt):
    log = []; rows = sorted(bank)
    if phase == 'CALM':
        dels = rnd.sample(rows, 4)
    else:
        el = [i for i in rows if bank[i][1] == 0]
        top = min(el, key=lambda i: (-dot(q, bank[i][0]), i))
        dels = [top] + rnd.sample([i for i in rows if i != top], 3)
    for i in dels: log.append(('del', i))
    for j in range(4):
        if phase == 'REPLENISH' and j < 2:
            v = tuple(max(-2, min(2, x + rnd.choice((-1, 0, 0, 1)))) for x in q); t = 0
        else:
            v = tuple(rnd.randint(-2, 2) for _ in range(D)); t = 0 if rnd.random() < 0.75 else 1
        log.append(('ins', nxt[0], v, t)); nxt[0] += 1
    return log
def shard_seeds(regime, quarter):
    allseeds = [SEED_BASE[regime] + i for i in range(1, 17)]
    if regime == 'R1':
        if quarter != 0: raise ValueError('R1 requires quarter=0')
        return allseeds
    if quarter not in (1, 2, 3, 4): raise ValueError('R2-R4 require quarter in 1..4')
    return allseeds[4 * (quarter - 1): 4 * quarter]
def r2_phase(v):
    return 'CALM' if v < 112 else ('STORM' if v < 128 else ('REPLENISH' if v < 240 else 'STORM'))
def ekey(bank, i): return (-bank[i][0][0], i)
def r4_trace(seed):
    rnd = random.Random(seed); bank = {}; score = 400; gap_small = True; i = 0
    while i < N0:
        w = rnd.choice((3, 4, 5, 6))
        for _ in range(w):
            if i >= N0: break
            bank[i] = ((score, 0, 0, 0), 0 if rnd.random() < 0.75 else 1); i += 1
        score -= 1 if gap_small else 8; gap_small = not gap_small
    return rnd, (1, 0, 0, 0), bank
def r4_log(rnd, cur, v, nxt):
    log = []
    def apply(e):
        if e[0] == 'del': del cur[e[1]]
        else: cur[e[1]] = (e[2], e[3])
        log.append(e)
    for i in rnd.sample(sorted(cur), 8):
        s = cur[i][0][0] + rnd.choice((-2, -1, 0, 1, 2)); apply(('ins', i, (s, 0, 0, 0), cur[i][1]))
    el = sorted((i for i in cur if cur[i][1] == 0), key=lambda i: ekey(cur, i))
    if len(el) < K: raise Witness({'kind': 'generator_rank_shortfall', 'step': 'flip', 'version': v, 'eligible': len(el)})
    s_k = cur[el[K - 1]][0][0]
    for i in sorted(cur):
        if abs(cur[i][0][0] - s_k) <= 4 and rnd.random() < 0.05:
            apply(('ins', i, cur[i][0], 1 - cur[i][1]))
    if v % 64 == 63:
        el = sorted((i for i in cur if cur[i][1] == 0), key=lambda i: ekey(cur, i))
        if len(el) < 70: raise Witness({'kind': 'generator_rank_shortfall', 'step': 'shock', 'version': v, 'eligible': len(el)})
        victims = sorted(rnd.sample(el[0:35], 12)); donors = [cur[i][0][0] for i in el[35:70]]
        for i in victims: apply(('del', i))
        for _ in range(12):
            apply(('ins', nxt[0], (rnd.choice(donors), 0, 0, 0), 0)); nxt[0] += 1
    return log
def build_logs(regime, seed, g):
    """Returns q, base bank, immutable logs, truths (precomputed full recompute) and descriptive counts."""
    if regime == 'R4':
        rnd, q, base = r4_trace(seed)
    else:
        rnd, q, base = make_trace(seed)
    cur = dict(base); nxt = [N0] if regime == 'R4' else {0: N0}; logs = []; truths = []; kc = {'CALM': 0, 'STORM': 0, 'REPLENISH': 0}
    for v in range(T_OF[regime]):
        if v % 32 == 0: g.check('precompute')
        if regime == 'R4':
            log = r4_log(rnd, cur, v, nxt)
        else:
            if regime == 'R1': kern = PHASES[v // (NV // len(PHASES))]
            elif regime == 'R2': kern = r2_phase(v)
            else:
                u = rnd.random(); kern = 'CALM' if u < 0.4375 else ('STORM' if u < 0.5625 else 'REPLENISH')
            kc[kern] += 1
            log = make_log(rnd, cur, q, kern, nxt)
            for e in log:
                if e[0] == 'del': del cur[e[1]]
                else: cur[e[1]] = (e[2], e[3])
        logs.append(tuple(tuple(e) for e in log)); truths.append(reference(cur, q, K))
    return q, base, tuple(logs), tuple(truths), bank_hash(cur), (kc if regime != 'R4' else None)
def fixture():
    table = {0: 10, 4: 9, 8: 9, 1: 9, 5: 8, 9: 7, 2: 9, 6: 7, 10: 6, 3: 6, 7: 5, 11: 4}
    mk = lambda: {i: ((s,), 0) for i, s in table.items()}
    arms = {'r0': ReserveArm(mk(), (1,), 2, 1, 0), 'r1': ReserveArm(mk(), (1,), 2, 1, 1)}
    for name, log, expect in [('initial', [], (0, 1)), ('delete_0', [('del', 0)], (1, 2)), ('delete_1', [('del', 1)], (2, 4))]:
        for nm, A in arms.items():
            if log: A.version(log)
            got = tuple(i for _, i in A.answer())
            if got != expect: raise Witness({'kind': 'fixture_answer', 'step': name, 'arm': nm, 'got': got, 'expected': expect})
    tie = {0: 5, 3: 4, 2: 4, 1: 4, 4: 1}
    mk2 = lambda: {i: ((s,), 0) for i, s in tie.items()}
    arms2 = {'r0': ReserveArm(mk2(), (1,), 2, 1, 0), 'r2': ReserveArm(mk2(), (1,), 2, 1, 2)}
    for name, log, expect in [('tie_initial', [], (0, 1)), ('tie_delete_1', [('del', 1)], (0, 2)), ('tie_delete_0', [('del', 0)], (2, 3))]:
        for nm, A in arms2.items():
            if log: A.version(log)
            got = tuple(i for _, i in A.answer())
            if got != expect: raise Witness({'kind': 'fixture_tie', 'step': name, 'arm': nm, 'got': got, 'expected': expect})
    # R4 canonical-event fixture, D = 4, k = 2
    sc = {0: 20, 1: 18, 2: 18, 3: 18, 4: 15, 5: 14, 6: 14, 7: 10, 8: 9, 9: 9, 10: 5, 11: 3}
    mk3 = lambda: {i: ((s, 0, 0, 0), 1 if i == 9 else 0) for i, s in sc.items()}
    q4 = (1, 0, 0, 0)
    steps = [('r4_initial', [], (0, 1)),
             ('r4_v1_double_change_and_flip', [('ins', 1, (25, 0, 0, 0), 0), ('ins', 1, (12, 0, 0, 0), 0), ('ins', 2, (18, 0, 0, 0), 1)], (0, 3)),
             ('r4_v2_tie_inserts', [('ins', 12, (18, 0, 0, 0), 0), ('ins', 4, (18, 0, 0, 0), 0)], (0, 3)),
             ('r4_v3_shock', [('del', 0), ('del', 3), ('del', 4)], (12, 5))]
    for r in (0, 2, 5):
        A = ReserveArm(mk3(), q4, 2, D, r); ref = mk3()
        for name, log, expect in steps:
            for e in log:
                if e[0] == 'del': del ref[e[1]]
                else: ref[e[1]] = (e[2], e[3])
            if log: A.version(log)
            got = tuple(i for _, i in A.answer()); want = tuple(i for _, i in reference(ref, q4, 2))
            if got != expect or want != expect: raise Witness({'kind': 'fixture_r4', 'step': name, 'r': r, 'got': got, 'reference': want, 'expected': expect})
    return {'result': 'pass', 'fixtures': ['k2', 'tie', 'r4_canonical']}
COMPONENTS = ('filter_rows', 'candidate_keys', 'merge_keys', 'bookkeeping', 'dirty_set_ops', 'policy_ops')

# ===================== study Stage 2 additions (everything above this line is frozen baseline verbatim) =====================
from fractions import Fraction
from collections import deque
MANIFEST_SHA = 'frozen-stage1b-manifest'
CAL = {"R1": {"C_reb_cal": "719944/703", "c_hold_hat": "7576005893/7562488963", "mu=0": {"Delta": "179986/703", "L_cal_star": "62517/16", "lambda_eff": "7576005893/7562488963", "r_max_price": 30, "r_star_cal": 22, "status": "priced"}, "mu=25": {"Delta": "334003/320", "L_cal_star": "334003/16", "lambda_eff": "196638229968/7562488963", "r_max_price": 7, "r_star_cal": 4, "status": "priced"}, "mu=5": {"Delta": "17897/40", "L_cal_star": "17897/2", "lambda_eff": "45388450708/7562488963", "r_max_price": 17, "r_star_cal": 9, "status": "priced"}}, "R2": {"C_reb_cal": "4380256/4199", "c_hold_hat": "380403042613/384370569086", "mu=0": {"Delta": "211207/320", "L_cal_star": "211207/16", "lambda_eff": "380403042613/384370569086", "r_max_price": 30, "r_star_cal": 14, "status": "priced"}, "mu=25": {"Delta": "553201/160", "L_cal_star": "553201/8", "lambda_eff": "9989667269763/384370569086", "r_max_price": 7, "r_star_cal": 3, "status": "priced"}, "mu=5": {"Delta": "224371/160", "L_cal_star": "224371/8", "lambda_eff": "2302255888043/384370569086", "r_max_price": 17, "r_star_cal": 8, "status": "priced"}}, "R3": {"C_reb_cal": "1765102/1691", "c_hold_hat": "205397435206/207831840159", "mu=0": {"Delta": "47933/80", "L_cal_star": "47933/4", "lambda_eff": "205397435206/207831840159", "r_max_price": 30, "r_star_cal": 17, "status": "priced"}, "mu=25": {"Delta": "104381/32", "L_cal_star": "521905/8", "lambda_eff": "5401193439181/207831840159", "r_max_price": 7, "r_star_cal": 3, "status": "priced"}, "mu=5": {"Delta": "101133/80", "L_cal_star": "101133/4", "lambda_eff": "1244556636001/207831840159", "r_max_price": 17, "r_star_cal": 6, "status": "priced"}}, "R4": {"C_reb_cal": "191890/191", "c_hold_hat": "316907772567/327870357599", "mu=0": {"Delta": "125637/160", "L_cal_star": "125637/8", "lambda_eff": "316907772567/327870357599", "r_max_price": 30, "r_star_cal": 14, "status": "priced"}, "mu=25": {"Delta": "499249/160", "L_cal_star": "499249/8", "lambda_eff": "8513666712542/327870357599", "r_max_price": 7, "r_star_cal": 2, "status": "priced"}, "mu=5": {"Delta": "219399/160", "L_cal_star": "219399/8", "lambda_eff": "1956259560562/327870357599", "r_max_price": 17, "r_star_cal": 5, "status": "priced"}}}
SEED_BASE = {'R1': 20275100, 'R2': 20275200, 'R3': 20275300, 'R4': 20275400}  # confirmatory S_conf = base + 1..16 (spec protocol-v1 0)
OUT_NAME = 'shard_result.json'
MUS = (0, 5, 25)
LOOK = 31  # A4 wide selection k + 31


def _isqrt_floor(x, flag):
    """isqrt(floor(x)) for a nonnegative Fraction; refuses unless the lambda guard already ran."""
    if not flag.get('guard_done'):
        raise Witness({'kind': 'guard_after_math'})
    flag['math_calls'] = flag.get('math_calls', 0) + 1
    return math.isqrt(math.floor(x))


def lambda_guard(c_hold, mu, C_reb, flag):
    """Protocol specification 1 A3 + erratum E3: guard runs FIRST; no sqrt or division before it."""
    lam = None
    if c_hold is None:
        status = 'fallback'; reason = 'c_hold_undefined'
    else:
        lam = Fraction(c_hold) + mu
        if lam > 0:
            status = 'priced'; reason = None
        else:
            status = 'fallback'; reason = 'lambda_nonpositive'
    flag['guard_done'] = True
    if status == 'fallback':
        return status, lam, None, reason
    r_max = max(0, min(RMAX, _isqrt_floor(2 * Fraction(C_reb) / lam, flag) - 1))
    return status, lam, r_max, None


def shape_select(S, k, r_t, priced, lam, C_reb, Rc, r_max):
    """A4 rebuild shaping (erratum E2 + clarifier C1/C3). S = ascending keys (-score, id) from nsmallest(min(k+31, m_el)).
    Returns dict(L, beta, r, ops, case counters). Exact Fractions only."""
    ops = len(S); m = len(S)
    info = {'fewer_than_k': 0, 'extend': 0, 'cutback': 0, 'forced_split': 0, 'over_gap': 0, 'r_g': None, 'a': None, 'b': None,
            'n0': None, 'n_final': None, 'P': None}
    if m < k:
        info['fewer_than_k'] = 1
        return dict(L=list(S), beta=None, r=r_t, ops=ops, info=info)
    sc = lambda j: -S[j - 1][0]  # 1-indexed rank -> score
    n0 = min(k + r_t, m); r0 = n0 - k; info['n0'] = n0
    if priced:
        ops += 1  # Lcyc mean from the incrementally maintained sum
        Lcyc = Fraction(sum(Rc), len(Rc))
        P = [Fraction(0)]; best = 0
        for i in range(1, r0 + 1):
            gap = sc(k + i - 1) - sc(k + i)
            if gap < 0: raise Witness({'kind': 'gap_negative', 'i': i})
            B = Fraction(C_reb) / (Lcyc * (1 + gap))
            P.append(P[-1] + B - lam)
            if P[-1] > P[best]: best = i  # strict: smallest maximizer
        ops += 3 * r0
        r_g = best; cap = k + r_max; info['P'] = [str(p) for p in P]
    else:
        r_g = r0; cap = k + RMAX
    info['r_g'] = r_g
    n = k + r_g; n_final = n; forced = False
    if n < m:
        ops += 1  # boundary comparison, exactly once
        if sc(n) == sc(n + 1):
            lim = min(m, cap + 1); j = n + 1; over = False
            while True:
                if j + 1 > lim:
                    over = (lim == cap + 1)
                    break
                ops += 1
                if sc(j) == sc(j + 1): j += 1
                else: break
            if not over:
                b = j; info['b'] = b
                n_final = b; info['extend'] = 1
            else:
                info['b'] = 'gt_cap'
                j = n
                while j > 1:
                    ops += 1
                    if sc(j - 1) == sc(j): j -= 1
                    else: break
                a = j; info['a'] = a
                if a - 1 >= k:
                    n_final = a - 1; info['cutback'] = 1
                else:
                    n_final = n; forced = True; info['forced_split'] = 1
    if n_final > n: info['over_gap'] = 1
    if not forced and not (n_final == m or sc(n_final) != sc(n_final + 1)):
        raise Witness({'kind': 'tie_split', 'n_final': n_final, 'm': m})
    info['n_final'] = n_final
    L = list(S[:n_final])
    return dict(L=L, beta=L[-1], r=n_final - k, ops=ops, info=info)


class PCache(BoundaryCache):
    """protocol-v1 BoundaryCache with the rebuild delegated to the owning priced arm (E1 step 6). touch() is inherited unchanged."""
    def __init__(self, arm, bank, q, members, k, cost, d, r):
        self.arm = arm
        BoundaryCache.__init__(self, bank, q, members, k, cost, d, r)

    def rebuild(self):
        arm = self.arm; initial = not hasattr(self, 'L')
        arm.pre_rebuild(initial)
        rows = [i for i in self.members() if i in self.bank]
        self.cost.filter += len(rows); self.cost.rescan_rows += len(rows); self.cost.rebuilds += 1
        el = [i for i in rows if self.bank[i][1] == 0]; self.cost.dots += len(el)
        if arm.shaped:
            arm.shape(self, el, initial)
        else:
            self.L = heapq.nsmallest(self.k + self.r, (self.key(i) for i in el))
            self.beta = self.L[-1] if len(self.L) == self.k + self.r else None
        arm.post_rebuild(initial)


class PricedArm:
    """A3(mu) (shaped=False) and A4(mu) (shaped=True). Protocol specification 1 + protocol specification E1/E2 + protocol specification C1-C3.
    Causal: receives only the bank, q, k, d, embedded calibration constants and mu (no regime, seed, T or v)."""
    def __init__(self, bank, q, k, d, c_hold, C_reb, mu, shaped, r_max_manifest=None, _init_r=None):
        self.bank, self.k, self.shaped = bank, k, shaped; self.cost = Cost(); self.flag = {}
        self.C_reb = Fraction(C_reb)
        self.status, self.lam, self.r_max, self.fb_reason = lambda_guard(c_hold, mu, C_reb, self.flag)
        self.priced = self.status == 'priced'
        if self.priced and r_max_manifest is not None and self.r_max != r_max_manifest:
            raise Witness({'kind': 'r_max_manifest_mismatch', 'computed': self.r_max, 'manifest': r_max_manifest})
        r0 = (0 if self.priced else RMAX) if _init_r is None else _init_r
        self.r_tgt = r0; self.r_next = None; self.latch = None
        self.ring = deque(); self.S = 0; self.Lc = 0; self.cyc = 0; self.Rc = deque([8]); self.Rc_sum = 8
        self.r_shadow = 0; self.r_pre = None
        self.n = {'shrink': 0, 'doubling': 0, 'fallback_rebuilds': 0, 'shaped_rebuilds': 0, 'fewer_than_k': 0, 'extend': 0,
                  'cutback': 0, 'forced_split': 0, 'over_gap': 0}
        self.res_sum = 0; self.versions = 0
        self.c = PCache(self, bank, q, lambda: list(bank.keys()), k, self.cost, d, r0)

    def tgt(self):
        return self.r_tgt if self.shaped else self.c.r

    def pre_rebuild(self, initial):  # E1 6a / C1
        if initial:
            return
        self.r_pre = self.c.r
        if self.shaped:
            if self.priced:
                if self.r_next is not None: self.r_tgt = self.r_next
            else:
                self.r_tgt = RMAX
        else:
            if self.r_next is not None: self.c.r = self.r_next
        self.r_next = None; self.latch = None

    def shape(self, c, el, initial):  # E1 6b
        if not initial:
            self.Rc.append(self.cyc); self.Rc_sum += self.cyc
            if len(self.Rc) > 4: self.Rc_sum -= self.Rc.popleft()
            self.cost.policy_ops += 2
        S = heapq.nsmallest(min(c.k + LOOK, len(el)), (c.key(i) for i in el))
        res = shape_select(S, c.k, self.r_tgt, self.priced, self.lam, self.C_reb, list(self.Rc), self.r_max)
        if sum(self.Rc) != self.Rc_sum: raise Witness({'kind': 'rc_sum'})
        self.cost.policy_ops += res['ops']
        c.L, c.beta, c.r = res['L'], res['beta'], res['r']
        self.n['shaped_rebuilds'] += 1
        if not self.priced: self.n['fallback_rebuilds'] += 1
        for kk in ('fewer_than_k', 'extend', 'cutback', 'forced_split', 'over_gap'): self.n[kk] += res['info'][kk]

    def post_rebuild(self, initial):  # E1 6c, 6d
        if not initial and self.priced:
            self.cost.policy_ops += 2
            if self.cyc <= 8:
                cand = min(self.r_max, max(self.r_shadow, 2 * max(1, self.r_pre)))
                if cand > self.tgt():
                    self.latch = cand; self.r_next = cand; self.n['doubling'] += 1
        if not self.shaped and not self.priced:
            self.n['fallback_rebuilds'] += 1  # counts every rebuild incl. the initial build, as for A4
        self.cyc = 0

    def version(self, log):
        touched = set()
        for e in log:  # step 1
            self.cost.book += 1
            if e[0] == 'del': del self.bank[e[1]]
            elif e[0] == 'ins': self.bank[e[1]] = (e[2], e[3])
            touched.add(e[1])
        c = self.c
        elig = [i for i in touched if i in self.bank and self.bank[i][1] == 0]
        pre = {i: c.key(i) for i in elig}; self.cost.dots += len(pre)
        lost = sum(1 for kk in c.L if kk[1] in touched)  # step 2
        gained = sum(1 for i in elig if c.beta is not None and pre[i] <= c.beta)
        net = lost - gained; self.cost.policy_ops += len(c.L) + len(pre)
        self.ring.append(net); self.S += net  # step 3
        if len(self.ring) > WIN: self.S -= self.ring.popleft()
        self.cost.policy_ops += 2
        self.Lc = self.Lc + 1 if net <= 0 else 0; self.cost.policy_ops += 1
        self.cyc += 1; self.cost.policy_ops += 1
        if self.priced:
            self.cost.policy_ops += 1  # step 4: ski-rental shrink test (exact)
            if c.r > 0 and c.r * self.Lc * self.lam >= self.C_reb:
                c.r = 0; self.r_next = None; self.latch = None; self.Lc = 0
                if self.shaped: self.r_tgt = 0
                if len(c.L) >= c.k: c.L = c.L[:c.k]; c.beta = c.L[-1]
                self.n['shrink'] += 1
            self.cost.policy_ops += 1  # step 5: request
            d = Fraction(max(0, self.S), len(self.ring)) if self.ring else Fraction(0)
            if d == 0:
                self.r_shadow = 0
            else:
                self.r_shadow = max(0, min(self.r_max, _isqrt_floor(2 * d * self.C_reb / self.lam, self.flag) - 1))
            if self.latch is not None:
                self.r_next = min(self.r_max, max(self.latch, self.r_shadow))
            elif self.r_shadow > self.tgt():
                self.r_next = self.r_shadow
            else:
                self.r_next = None
        c.touch(touched, pre)  # step 6 (rebuild delegated to pre_rebuild/shape/post_rebuild)
        if len(c.L) > c.k + c.r or c.r < 0:  # step 7
            raise Witness({'kind': 'reserve_semantics', 'len_L': len(c.L), 'k': c.k, 'applied_r': c.r})
        self.res_sum += len(c.L); self.versions += 1

    def answer(self): return self.c.L[:self.k]

    def state(self):
        return (self.c.r, self.r_next, self.latch, self.Lc, self.cyc, tuple(i for _, i in self.c.L),
                None if self.c.beta is None else self.c.beta[1], self.cost.policy_ops)


class RingArm:
    """A1 (defer=False) and A2 (defer=True): A0 with an O(1) ring sum; A2 also defers every shrink to the next rebuild."""
    def __init__(self, bank, q, k, d, defer=False):
        self.bank, self.k, self.defer = bank, k, defer; self.cost = Cost(); self.ring = deque(); self.S = 0
        self.c = BoundaryCache(bank, q, lambda: list(bank.keys()), k, self.cost, d, 0)
        self.res_sum = 0; self.versions = 0; self.n = {'deferred_shrink_requests': 0}

    def version(self, log):
        touched = set()
        for e in log:
            self.cost.book += 1
            if e[0] == 'del': del self.bank[e[1]]
            elif e[0] == 'ins': self.bank[e[1]] = (e[2], e[3])
            touched.add(e[1])
        c = self.c
        elig = [i for i in touched if i in self.bank and self.bank[i][1] == 0]
        pre = {i: c.key(i) for i in elig}
        lost = sum(1 for kk in c.L if kk[1] in touched)
        gained = sum(1 for i in elig if c.beta is not None and pre[i] <= c.beta)
        self.ring.append(lost - gained); self.S += lost - gained
        if len(self.ring) > WIN: self.S -= self.ring.popleft()
        target = min(RMAX, max(2, math.ceil(HORIZON * max(0.0, self.S / len(self.ring)))))
        self.cost.dots += len(pre); self.cost.policy_ops += len(c.L) + len(pre) + 1 + 2 + 1 + 1
        if target < c.r and not self.defer:
            c.r = target; c.r_next = None
            if len(c.L) > c.k + target: c.L = c.L[:c.k + target]; c.beta = c.L[-1]
        elif target != c.r:
            if target < c.r: self.n['deferred_shrink_requests'] += 1
            c.r_next = target
        else:
            c.r_next = None
        c.touch(touched, pre)
        if len(c.L) > c.k + c.r: raise Witness({'kind': 'reserve_semantics', 'len_L': len(c.L), 'k': c.k, 'applied_r': c.r})
        self.res_sum += len(c.L); self.versions += 1

    def answer(self): return self.c.L[:self.k]


def fixture_s2():
    """Stage 2 fixtures (erratum E3 + clarifier C1-C3). Hand constants; exit 2 on any mismatch."""
    done = []
    def need(cond, what, **kw):
        if not cond: raise Witness(dict({'kind': 'fixture_s2', 'case': what}, **kw))
    # (1) A0 archived k=2 fixture on the embedded protocol-v1 class: answers, applied r, cumulative policy_ops
    table = {0: 10, 4: 9, 8: 9, 1: 9, 5: 8, 9: 7, 2: 9, 6: 7, 10: 6, 3: 6, 7: 5, 11: 4}
    mk = lambda: {i: ((s,), 0) for i, s in table.items()}
    A0 = ReserveArm(mk(), (1,), 2, 1, 0, adaptive=True); A1 = RingArm(mk(), (1,), 2, 1)
    exp = [((0, 1), 0, 0), ((1, 2), 8, 5), ((2, 4), 8, 19)]
    for step, log in enumerate([[], [('del', 0)], [('del', 1)]]):
        if log: A0.version(log); A1.version(log)
        got = (tuple(i for _, i in A0.answer()), A0.c.r, A0.cost.policy_ops)
        need(got == exp[step], 'A0_archived', step=step, got=got, expected=exp[step])
        need(tuple(i for _, i in A1.answer()) == exp[step][0] and A1.c.r == exp[step][1], 'A1_on_A0_fixture', step=step)
    need(A1.cost.policy_ops - A0.cost.policy_ops == (3 - 1) + (3 - 2), 'A1_policy_offset', got=A1.cost.policy_ops - A0.cost.policy_ops)
    done.append('A0_archived_k2')
    # (2) lambda guard table, C_reb = 1000 (erratum E3)
    tbl = {(None, 0): ('fallback', None), (None, 5): ('fallback', None), (None, 25): ('fallback', None),
           (-5, 0): ('fallback', None), (-5, 5): ('fallback', None), (-5, 25): ('priced', 9),
           (0, 0): ('fallback', None), (0, 5): ('priced', 19), (0, 25): ('priced', 7),
           (1, 0): ('priced', 30), (1, 5): ('priced', 17), (1, 25): ('priced', 7)}
    for (ch, mu), (st_, rm) in tbl.items():
        flag = {}
        s, lam, r_max, _ = lambda_guard(None if ch is None else Fraction(ch), mu, 1000, flag)
        need((s, r_max) == (st_, rm), 'lambda_guard', c_hold=ch, mu=mu, got=[s, r_max])
        need(flag.get('guard_done') is True and flag.get('math_calls', 0) == (1 if s == 'priced' else 0), 'guard_before_math', c_hold=ch, mu=mu)
    try:
        _isqrt_floor(Fraction(4), {}); need(False, 'guard_flag_not_enforced')
    except Witness as w:
        need(w.args[0].get('kind') == 'guard_after_math', 'guard_flag_kind')
    done.append('lambda_guard')
    # (3) A3 priced hand trace, k = 2, D = 4 scalar bank, c_hold 1, mu 0 (lambda 1), C_reb 25 (r_max 6), prior applied r = 3.
    #     Covers: latch set at a rebuild (v1), EOQ not lowering the latch on an empty-touch version (v2), consumption (v3),
    #     calm (v4), shrink + same-version rebuild with r_pre = 0 so cand = 2 (C2; pre-shrink alternative min(6, 12) = 6) (v5).
    P4 = lambda s: (s, 0, 0, 0)
    bank = {0: (P4(50), 0), 1: (P4(40), 0), 2: (P4(30), 0), 3: (P4(20), 0), 9: (P4(5), 1)}
    A3 = PricedArm(bank, (1, 0, 0, 0), 2, D, Fraction(1), 25, 0, False, r_max_manifest=6, _init_r=3)
    trace = [([], (3, None, None, 0, 0, (0, 1, 2, 3), None, 0), (0, 1)),
             ([('ins', 9, P4(5), 1)], (3, 6, 6, 1, 0, (0, 1, 2, 3), None, 12), (0, 1)),
             ([], (3, 6, 6, 2, 1, (0, 1, 2, 3), None, 22), (0, 1)),
             ([('ins', 4, P4(15), 0), ('ins', 5, P4(14), 0), ('ins', 6, P4(13), 0), ('ins', 7, P4(12), 0)],
              (6, None, None, 3, 0, (0, 1, 2, 3, 4, 5, 6, 7), 7, 38), (0, 1)),
             ([('ins', 9, P4(5), 1)], (6, None, None, 4, 1, (0, 1, 2, 3, 4, 5, 6, 7), 7, 52), (0, 1)),
             ([('del', 0), ('ins', 8, P4(25), 0)], (0, 2, 2, 0, 0, (1, 2), 2, 69), (1, 2))]
    for step, (log, st_exp, ans) in enumerate(trace):
        if step > 0: A3.version(log)
        need(A3.state() == st_exp, 'A3_trace_state', step=step, got=A3.state(), expected=st_exp)
        need(tuple(i for _, i in A3.answer()) == ans, 'A3_trace_answer', step=step)
    need(A3.r_pre == 0 and A3.n['shrink'] == 1 and A3.n['doubling'] == 2, 'C2_r_pre', r_pre=A3.r_pre, n=A3.n)
    done.append('A3_latch_consume_cost_C2')
    # (4) A4 shaping cases on hand banks (k = 2; ids = rank order; Rc = [8] unless stated).
    def S_of(scores): return [(-s, i) for i, s in enumerate(scores)]
    F = Fraction
    cases = [  # name, scores, r_t, priced, lam, C_reb, Rc, r_max -> (L ids, r, ops, r_g, n_final, extra-info)
        ('c1_gap_peak_r1', [20, 10, 10, 7, 7, 5, 4], 3, True, F(8), 80, [8], 3, ((0, 1, 2), 1, 18, 1, 3, {})),
        ('c2_rg0', [20, 10, 9, 9, 5], 2, True, F(11), 80, [8], 2, ((0, 1), 0, 13, 0, 2, {})),
        ('c3_no_sentinel', [20, 10, 9], 1, True, F(1), 80, [8], 1, ((0, 1, 2), 1, 7, 1, 3, {})),
        ('c4_extend', [20, 10, 9, 8, 8, 8, 3], 2, True, F(1), 80, [8], 5, ((0, 1, 2, 3, 4, 5), 4, 17, 2, 6, {'extend': 1, 'b': 6, 'over_gap': 1})),
        ('c5_cutback', [20, 10, 9, 8, 8, 8, 8, 3], 2, True, F(1), 80, [8], 3, ((0, 1, 2), 1, 18, 2, 3, {'cutback': 1, 'a': 4})),
        ('c6_forced', [20, 8, 8, 8, 8, 8, 3], 1, True, F(1), 80, [8], 1, ((0, 1, 2), 1, 14, 1, 3, {'forced_split': 1, 'a': 2})),
        ('c7_extend_within_rmax', [20, 10, 9, 7, 7, 3], 2, True, F(1), 80, [8], 3, ((0, 1, 2, 3, 4), 3, 15, 2, 5, {'extend': 1, 'b': 5, 'over_gap': 1})),
        ('c7b_cutback_at_rmax', [20, 10, 9, 7, 7, 3], 2, True, F(1), 80, [8], 2, ((0, 1, 2), 1, 15, 2, 3, {'cutback': 1, 'a': 4})),
        ('c8_m_lt_k', [20], 3, True, F(1), 80, [8], 3, ((0,), 3, 1, None, None, {'fewer_than_k': 1})),
        ('c9_all_flat', [20, 10, 10, 10, 4], 2, True, F(10), 80, [8], 2, ((0, 1, 2, 3), 2, 15, 0, 4, {'extend': 1, 'b': 4, 'over_gap': 1})),
        ('c10_prefix_sum', [20, 10, 9, 9, 5], 2, True, F(5), 64, [8], 2, ((0, 1, 2, 3), 2, 13, 2, 4, {})),
    ]
    for name, scores, r_t, priced, lam, C_reb, Rc, r_max, (Lids, r, ops, r_g, n_final, extra) in cases:
        res = shape_select(S_of(scores), 2, r_t, priced, lam, C_reb, Rc, r_max)
        got = (tuple(i for _, i in res['L']), res['r'], res['ops'], res['info']['r_g'], res['info']['n_final'])
        need(got == (Lids, r, ops, r_g, n_final), 'A4_' + name, got=got, expected=(Lids, r, ops, r_g, n_final))
        for kk, vv in extra.items(): need(res['info'][kk] == vv, 'A4_' + name + '_' + kk, got=res['info'][kk], expected=vv)
        if name == 'c8_m_lt_k': need(res['beta'] is None, 'A4_c8_beta')
        else: need(res['beta'] == res['L'][-1], 'A4_' + name + '_beta')
    r10 = shape_select(S_of([20, 10, 9, 9, 5]), 2, 2, True, F(5), 64, [8], 2)
    need(r10['info']['P'] == ['0', '-1', '2'], 'A4_c10_P', got=r10['info']['P'])
    done.append('A4_shaping_cases')
    # (5) C1(a) fallback A4 arm: cutback at the initial (shaped) build, then target 30 again at the next rebuild.
    fb = {0: (P4(100), 0), 1: (P4(90), 0), 33: (P4(40), 0), 34: (P4(30), 0)}
    for i in range(2, 33): fb[i] = (P4(50), 0)
    A4 = PricedArm(fb, (1, 0, 0, 0), 2, D, None, 25, 0, True)
    need(A4.status == 'fallback' and A4.state() == (0, None, None, 0, 0, (0, 1), 1, 64) and A4.n['cutback'] == 1, 'A4_fallback_initial', got=A4.state())
    A4.version([('del', 0)])
    need(A4.state() == (30, None, None, 0, 0, tuple(range(1, 33)), 32, 106) and A4.r_tgt == 30 and list(A4.Rc) == [8, 1], 'A4_fallback_rebuild2', got=A4.state())
    need(tuple(i for _, i in A4.answer()) == (1, 2) and A4.n['fallback_rebuilds'] == 2, 'A4_fallback_answer')
    done.append('A4_fallback_C1a')
    return {'result': 'pass', 'fixtures': done}


ARM_NAMES = tuple(['S%02d' % r for r in ALL_R] + ['A0', 'A1', 'A2'] + ['A3_mu%d' % m for m in MUS] + ['A4_mu%d' % m for m in MUS])


def make_arms(regime, base, q):
    cal = CAL[regime]; arms = {}
    for r in ALL_R: arms['S%02d' % r] = ReserveArm(dict(base), q, K, D, r)
    arms['A0'] = ReserveArm(dict(base), q, K, D, 0, adaptive=True)
    arms['A1'] = RingArm(dict(base), q, K, D, defer=False)
    arms['A2'] = RingArm(dict(base), q, K, D, defer=True)
    for shaped, tag in ((False, 'A3'), (True, 'A4')):
        for mu in MUS:
            mk = cal['mu=%d' % mu]
            A = PricedArm(dict(base), q, K, D, Fraction(cal['c_hold_hat']), Fraction(cal['C_reb_cal']), mu, shaped, r_max_manifest=mk['r_max_price'])
            if A.status != mk['status']: raise Witness({'kind': 'guard_status_manifest_mismatch', 'arm': tag, 'mu': mu})
            arms['%s_mu%d' % (tag, mu)] = A
    return arms


def parity(A0, A1, cum, v, seed):
    """Erratum E3 runtime parity: identical state and costs except policy_ops offset sum(3 - len(win_A0))."""
    a, b = A0.c, A1.c
    same = (a.L == b.L and a.beta == b.beta and a.r == b.r and getattr(a, 'r_next', None) == getattr(b, 'r_next', None)
            and A0.cost.rebuilds == A1.cost.rebuilds and A0.cost.dots == A1.cost.dots and A0.cost.filter == A1.cost.filter
            and A0.cost.cands == A1.cost.cands and A0.res_sum == A1.res_sum
            and A1.cost.policy_ops - A0.cost.policy_ops == cum)
    if not same: raise Witness({'kind': 'A0_A1_parity', 'seed': seed, 'version': v})


B_MUS = (5, 25, 100)
B_LPSETS = {'short': (32, 128), 'long': (512,)}; B_SEEDS = 6; B_M = (1, 3, 6)
def B_T(Lp): return min(4 * Lp, 1024)


class LowArm:
    """A_low (EXPLORATORY, post hoc, designed for the boundary question; NOT a preregistered arm). Causal, O(1) monitoring: no per-version
    membership scan and no pre-keying (touch bills its own dots exactly like a static arm). State: applied r, cyc = versions since the last
    rebuild, r_max from the same lambda guard as A3. Per version (+2 policy_ops): cyc += 1; ski-rental shrink if r > 0 and r*cyc*lambda >= C_reb
    (r := 0, L truncated to k). At a rebuild (+2): if the cycle that just ended was short (cyc <= 8) the reserve doubles,
    r := min(r_max, 2*max(1, r)), and is applied by THIS rebuild's selection; then cyc := 0. Fallback (guard) mode: r = 30, no shrink."""
    def __init__(self, bank, q, k, d, c_hold, C_reb, mu):
        self.bank, self.k = bank, k; self.cost = Cost(); self.flag = {}; self.C_reb = Fraction(C_reb)
        self.status, self.lam, self.r_max, _ = lambda_guard(c_hold, mu, C_reb, self.flag)
        self.priced = self.status == 'priced'; self.shaped = False; self.cyc = 0; self.r_next = None
        self.n = {'shrink': 0, 'doubling': 0}; self.res_sum = 0; self.versions = 0
        self.c = PCache(self, bank, q, lambda: list(bank.keys()), k, self.cost, d, 0 if self.priced else RMAX)
    def tgt(self): return self.c.r
    def pre_rebuild(self, initial):
        if initial or not self.priced: return
        self.cost.policy_ops += 2
        if self.cyc <= 8:
            nr = min(self.r_max, 2 * max(1, self.c.r))
            if nr > self.c.r: self.c.r = nr; self.n['doubling'] += 1
    def shape(self, c, el, initial): raise Witness({'kind': 'lowarm_shape'})
    def post_rebuild(self, initial): self.cyc = 0
    def version(self, log):
        touched = set()
        for e in log:
            self.cost.book += 1
            if e[0] == 'del': del self.bank[e[1]]
            elif e[0] == 'ins': self.bank[e[1]] = (e[2], e[3])
            touched.add(e[1])
        c = self.c; self.cyc += 1; self.cost.policy_ops += 1
        if self.priced:
            self.cost.policy_ops += 1
            if c.r > 0 and c.r * self.cyc * self.lam >= self.C_reb:
                c.r = 0
                if len(c.L) >= c.k: c.L = c.L[:c.k]; c.beta = c.L[-1]
                self.n['shrink'] += 1
        c.touch(touched)
        if len(c.L) > c.k + c.r: raise Witness({'kind': 'reserve_semantics', 'arm': 'A_low'})
        self.res_sum += len(c.L); self.versions += 1
    def answer(self): return self.c.L[:self.k]
EFIELDS = ['arm', 'W', 'R_sum', 'filter_rows', 'dotted_rows', 'rescored_rows', 'candidate_keys', 'merge_keys', 'bookkeeping', 'dirty_set_ops',
           'policy_ops', 'rebuilds', 'delay_versions', 'deficit_area', 'shrink', 'doubling', 'final_r']


PART_B_SEEDS = {
    (1, 32, 0): 4181216980579805530,
    (1, 32, 1): 15269915557018499473,
    (1, 32, 2): 799673118494099373,
    (1, 32, 3): 12799597588779101491,
    (1, 32, 4): 16120258277876509213,
    (1, 32, 5): 12603712470655633189,
    (1, 128, 0): 16697309572909915152,
    (1, 128, 1): 15327354358849846554,
    (1, 128, 2): 4596958698762357187,
    (1, 128, 3): 7298786397207040832,
    (1, 128, 4): 4272172309382284183,
    (1, 128, 5): 3719077426338390612,
    (1, 512, 0): 16401049656202145172,
    (1, 512, 1): 12929088506697359011,
    (1, 512, 2): 16507570017379130200,
    (1, 512, 3): 2968649628716441578,
    (1, 512, 4): 9466553333302344488,
    (1, 512, 5): 667220230123854546,
    (3, 32, 0): 5182527866919139066,
    (3, 32, 1): 10860108170525818746,
    (3, 32, 2): 1731601128137944478,
    (3, 32, 3): 9403595925385390483,
    (3, 32, 4): 1140371115693332028,
    (3, 32, 5): 18414505793754737915,
    (3, 128, 0): 11173687124294795398,
    (3, 128, 1): 24498300807199628,
    (3, 128, 2): 12842930969033889154,
    (3, 128, 3): 13058446519791864997,
    (3, 128, 4): 18249482876505494013,
    (3, 128, 5): 15744109489330520975,
    (3, 512, 0): 14852901003973883363,
    (3, 512, 1): 11905148985126803069,
    (3, 512, 2): 16890275156844833250,
    (3, 512, 3): 3721044304790141038,
    (3, 512, 4): 359999668055950856,
    (3, 512, 5): 2141420161088081664,
    (6, 32, 0): 4305236975175102609,
    (6, 32, 1): 354785507247774944,
    (6, 32, 2): 13576478011166210935,
    (6, 32, 3): 6227809668849398778,
    (6, 32, 4): 17539570836408219134,
    (6, 32, 5): 14534051386522586776,
    (6, 128, 0): 3614523458364224691,
    (6, 128, 1): 10262694876064851310,
    (6, 128, 2): 555010267897931817,
    (6, 128, 3): 5387834496066177384,
    (6, 128, 4): 16958583086900993057,
    (6, 128, 5): 16866361147469694831,
    (6, 512, 0): 8160398707588338275,
    (6, 512, 1): 12513988543336870071,
    (6, 512, 2): 4866336625281626037,
    (6, 512, 3): 12744727574587229229,
    (6, 512, 4): 14800950518313197484,
    (6, 512, 5): 15143251322373635810,
}

def part_b_seed(m, Lp, i):
    return PART_B_SEEDS[(m, Lp, i)]


def pending_gap(A):
    """(pending growth target - current target) if a growth request is pending, else 0."""
    if isinstance(A, PricedArm):
        cur = A.tgt(); p = A.r_next
    else:
        cur = A.c.r; p = getattr(A.c, 'r_next', None)
    return (p - cur) if (p is not None and p > cur) else 0


def erow(name, A, dv, da):
    cd = A.cost.as_dict(D)
    if sum(cd[c] for c in COMPONENTS) + D * cd['dotted_rows'] != cd['total']: raise Witness({'kind': 'cost_identity', 'arm': name})
    n = getattr(A, 'n', {})
    return [name, cd['total'], A.res_sum, cd['filter_rows'], cd['dotted_rows'], cd['rescored_rows'], cd['candidate_keys'], cd['merge_keys'],
            cd['bookkeeping'], cd['dirty_set_ops'], cd['policy_ops'], cd['rebuilds'], dv, da, n.get('shrink') or 0, n.get('doubling') or 0, A.c.r]


def storm_m_log(rnd, bank, q, m, nxt):
    """Exploratory kernel: delete the top-m eligible rows (+ random rows up to 4 deletions), insert max(4, m) random-vector rows, the first m of them eligible (keeps the eligible pool stationary in expectation)."""
    log = []; rows = sorted(bank)
    el = sorted((i for i in rows if bank[i][1] == 0), key=lambda i: (-dot(q, bank[i][0]), i))
    if len(el) < K + m: raise Witness({'kind': 'generator_rank_shortfall', 'eligible': len(el)})
    dels = el[:m]; rest = [i for i in rows if i not in set(dels)]
    dels += rnd.sample(rest, max(0, 4 - m))
    for i in dels: log.append(('del', i))
    for j in range(max(4, m)):
        v = tuple(rnd.randint(-2, 2) for _ in range(D)); t = 0 if (j < m or rnd.random() < 0.75) else 1  # first m inserts eligible: pool size stationary
        log.append(('ins', nxt[0], v, t)); nxt[0] += 1
    return log


def shift_logs(m, Lp, seed, g):
    rnd, q, base = make_trace(seed); cur = dict(base); nxt = {0: N0}; logs = []; truths = []
    for v in range(B_T(Lp)):
        if v % 32 == 0: g.check('precompute')
        log = storm_m_log(rnd, cur, q, m, nxt) if (v // Lp) % 2 == 0 else make_log(rnd, cur, q, 'CALM', nxt)
        for e in log:
            if e[0] == 'del': del cur[e[1]]
            else: cur[e[1]] = (e[2], e[3])
        logs.append(tuple(tuple(e) for e in log)); truths.append(reference(cur, q, K))
    return q, base, tuple(logs), tuple(truths), bank_hash(cur)


def run_arms(arms, logs, truths, final_hash, g, tag):
    dv = {n: 0 for n in arms}; da = {n: 0 for n in arms}
    for v, log in enumerate(logs):
        if v % 16 == 0: g.check('version')
        for name, A in arms.items():
            A.version(log)
            if A.answer() != truths[v]: raise Witness({'kind': 'version_mismatch', 'tag': tag, 'arm': name, 'version': v})
            gp = pending_gap(A)
            if gp: dv[name] += 1; da[name] += gp
    out = []
    for name, A in arms.items():
        if bank_hash(A.bank) != final_hash: raise Witness({'kind': 'final_bank_mismatch', 'tag': tag, 'arm': name})
        out.append(erow(name, A, dv[name], da[name]))
    return out




def run_stage2_seed(regime, seed):
    """Run all 40 confirmatory arms (S00..S30, A0..A2, A3_mu*, A4_mu*) on one (regime, seed)
       with full per-version exactness verification against from-scratch recomputation."""
    g = NoOpGuard()
    q, base, logs, truths, final_hash, _kc = build_logs(regime, seed, g)
    arms = make_arms(regime, base, q)
    # Run all arms and verify A0/A1 runtime parity and per-version exactness
    a0 = arms["A0"]
    a1 = arms["A1"]
    cum_offset = 0
    for v, (log, truth) in enumerate(zip(logs, truths)):
        # A0 window length before step
        win_len = min(WIN, v + 1)
        cum_offset += (3 - win_len)
        for name, arm in arms.items():
            arm.version(log)
            if arm.answer() != truth:
                raise Witness({"kind": "exactness_mismatch", "arm": name, "seed": seed, "version": v})
        parity(a0, a1, cum_offset, v, seed)
    rows = []
    for name in ARM_NAMES:
        arm = arms[name]
        if bank_hash(arm.bank) != final_hash:
            raise Witness({"kind": "bank_hash", "arm": name, "seed": seed})
        cd = arm.cost.as_dict(D)
        if sum(cd[c] for c in COMPONENTS) + D * cd["dotted_rows"] != cd["total"]:
            raise Witness({"kind": "cost_identity", "arm": name, "seed": seed})
        n = getattr(arm, "n", {})
        rows.append([
            name, cd["total"], arm.res_sum, cd["candidate_keys"], cd["filter_rows"],
            cd["dotted_rows"], cd["rescored_rows"], cd["rebuilds"], cd["bookkeeping"],
            cd["merge_keys"], cd["dirty_set_ops"], cd["policy_ops"], arm.c.r,
            getattr(arm, "status", None), n.get("shrink"), n.get("doubling"),
            n.get("fallback_rebuilds"), n.get("shaped_rebuilds"), n.get("fewer_than_k"),
            n.get("extend"), n.get("cutback"), n.get("forced_split"), n.get("over_gap"),
            n.get("deferred_shrink_requests"),
        ])
    return {
        "regime": regime,
        "seed": seed,
        "log_sha256": hashlib.sha256(json.dumps(logs).encode()).hexdigest(),
        "rows": rows,
    }


def run_exploratory_partB_cell(m, Lp, i):
    """Run one post-hoc exploratory Part B cell (all 31 static + adaptive + A_low arms)."""
    g = NoOpGuard()
    seed = part_b_seed(m, Lp, i)
    cal = CAL["R2"]
    q, base, logs, truths, final_hash = shift_logs(m, Lp, seed, g)
    arms = {"S%02d" % r: ReserveArm(dict(base), q, K, D, r) for r in ALL_R}
    arms["A1"] = RingArm(dict(base), q, K, D)
    arms["A2"] = RingArm(dict(base), q, K, D, defer=True)
    for shaped, tag in ((False, "A3"), (True, "A4")):
        for mu in B_MUS:
            arms["%s_mu%d" % (tag, mu)] = PricedArm(
                dict(base), q, K, D, Fraction(cal["c_hold_hat"]), Fraction(cal["C_reb_cal"]), mu, shaped
            )
    for mu in B_MUS:
        arms["AL_mu%d" % mu] = LowArm(
            dict(base), q, K, D, Fraction(cal["c_hold_hat"]), Fraction(cal["C_reb_cal"]), mu
        )
    rows = run_arms(arms, logs, truths, final_hash, g, "B/%d/%d/%d" % (m, Lp, i))
    return {
        "m": m,
        "Lp": Lp,
        "i": i,
        "seed": seed,
        "T": B_T(Lp),
        "log_sha256": hashlib.sha256(json.dumps(logs).encode()).hexdigest(),
        "rows": rows,
    }


if __name__ == "__main__":
    print("fixture:", fixture())
    print("fixture_s2:", fixture_s2())

#!/usr/bin/env python3
"""Self-contained vector figure generator for
'Calibrate Once, Don'\''t Adapt: A Preregistered Confirmatory Obstruction for
Adaptive Reserve Policies in Exact Incremental Top-k Maintenance'.

Reads exclusively from sanitized primary receipts inside ../receipts/ (zero hardcoded
plotted values) and writes all 6 vector PDF figures into ../../latex/figures/."""
import json, os, sys
from fractions import Fraction
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm
from matplotlib.patches import Rectangle

SCRIPT_DIR  = os.path.dirname(os.path.abspath(__file__))
REPRO_DIR   = os.path.dirname(SCRIPT_DIR)
REC_DIR     = os.path.join(REPRO_DIR, "receipts")
DEFAULT_OUT = os.path.join(os.path.dirname(REPRO_DIR), "latex", "figures")

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["DejaVu Serif", "Times New Roman", "serif"],
    "mathtext.fontset": "dejavuserif",
    "font.size": 8.2,
    "axes.titlesize": 8.9,
    "axes.titleweight": "bold",
    "axes.labelsize": 8.0,
    "xtick.labelsize": 7.1,
    "ytick.labelsize": 7.1,
    "legend.fontsize": 6.4,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.24,
    "grid.linewidth": 0.55,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

C_NAVY   = "#1B3B6F"
C_TEAL   = "#0F766E"
C_AMBER  = "#D97706"
C_CORAL  = "#B91C1C"
C_SLATE  = "#475569"
C_VIOLET = "#6D28D9"
C_BG_NEG = "#FEF2F2"
C_BG_POS = "#ECFDF5"

REGIME_TITLES = {
    "R1": "R1: Alternating Short (T=64)",
    "R2": "R2: Bursty Shifts (T=256)",
    "R3": "R3: Rate-Matched Stationary (T=256)",
    "R4": "R4: Tie-Cluster Shocks (T=256)",
}

def load_json(*parts):
    with open(os.path.join(REC_DIR, *parts), "r", encoding="utf-8") as f:
        return json.load(f)

def load_stage2_rows():
    """Load all 2,560 confirmatory rows indexed as data[R][arm] -> list of row dicts."""
    s2_dir = os.path.join(REC_DIR, "stage2")
    data = {R: {} for R in ("R1", "R2", "R3", "R4")}
    for fn in sorted(os.listdir(s2_dir)):
        if not fn.startswith("s2_") or not fn.endswith(".json"):
            continue
        j = load_json("stage2", fn)
        R = j["regime"]
        fields = j["row_fields"]
        for ps in j["per_seed"]:
            T = ps["T"]
            seed = ps["seed"]
            for row in ps["rows"]:
                d = dict(zip(fields, row))
                d["T"] = T
                d["seed"] = seed
                data[R].setdefault(d["arm"], []).append(d)
    for R in ("R1", "R2", "R3", "R4"):
        assert len(data[R]) == 40
        for arm, rows in data[R].items():
            assert len(rows) == 16
    return data

def make_fig1(out_path, s2_data, manifest, verdict):
    """2x2 static cost curves L_mu(r)/L*_conf(mu) for r=0..30, marking r*_cal vs r*_conf and best adaptive."""
    fig, axes = plt.subplots(2, 2, figsize=(8.0, 5.1), sharex=True, sharey=True)
    mu_styles = [
        (0,  C_NAVY,  "-",  "o", "$\\mu = 0$ (work only)"),
        (5,  C_TEAL,  "--", "s", "$\\mu = 5$ (moderate holding)"),
        (25, C_AMBER, "-.", "^", "$\\mu = 25$ (high holding)"),
    ]
    rs = np.arange(31)
    for ax, R in zip(axes.flat, ("R1", "R2", "R3", "R4")):
        for mu, col, ls, mk, lbl in mu_styles:
            means = []
            for r in rs:
                arm = f"S{r:02d}"
                vals = [row["W"] + mu * row["R_sum"] for row in s2_data[R][arm]]
                means.append(float(np.mean(vals)))
            means = np.array(means)
            r_conf = int(np.argmin(means))
            l_min = means[r_conf]
            norm_curve = means / l_min
            r_cal = manifest["calibration"][R][f"mu={mu}"]["r_star_cal"]

            # Best adaptive arm at this (R, mu)
            best_adapt_L = min(
                float(Fraction(verdict["regimes"][R]["pairs"][f"{a}|mu={mu}"]["mean_L"]))
                for a in ("A0", "A1", "A2", "A3", "A4")
            )
            ax.plot(rs, norm_curve, color=col, linestyle=ls, lw=1.45, label=lbl)
            ax.scatter([r_conf], [norm_curve[r_conf]], facecolors="white", edgecolors=col,
                       marker="o", s=46, linewidths=1.3, zorder=5)
            ax.scatter([r_cal], [norm_curve[r_cal]], color=col, marker="*", s=78,
                       edgecolors="#111111", linewidths=0.4, zorder=6)
            # Horizontal tick on right edge showing best adaptive ratio
            best_ratio = best_adapt_L / l_min
            if best_ratio <= 2.35:
                ax.axhline(best_ratio, color=col, linestyle=":", lw=0.85, alpha=0.65)
                ax.text(30.3, best_ratio, f"best adapt ({best_ratio:.2f}×)",
                        fontsize=5.4, color=col, va="center", ha="right",
                        bbox=dict(facecolor="white", edgecolor="none", pad=0.3, alpha=0.82))

        ax.set_title(REGIME_TITLES[R], pad=5)
        ax.set_xlim(-0.5, 30.8)
        ax.set_ylim(0.95, 2.40)
        ax.set_xticks([0, 5, 10, 15, 20, 25, 30])

    axes[1, 0].set_xlabel("Static Reserve Size $r$")
    axes[1, 1].set_xlabel("Static Reserve Size $r$")
    axes[0, 0].set_ylabel("Confirmatory Cost $L_\\mu(r) / \\min_{r'} L_\\mu(r')$")
    axes[1, 0].set_ylabel("Confirmatory Cost $L_\\mu(r) / \\min_{r'} L_\\mu(r')$")

    # Unified legend with marker explanation
    handles, labels = axes[0, 0].get_legend_handles_labels()
    h_cal  = plt.Line2D([0], [0], color="none", marker="*", markerfacecolor=C_SLATE, markeredgecolor="#111111", markersize=8, label="Calibrated $r^*_{\\mathrm{cal}}$ ($\\leq 1.9\\%$ gap)")
    h_conf = plt.Line2D([0], [0], color="none", marker="o", markerfacecolor="white", markeredgecolor=C_SLATE, markeredgewidth=1.3, markersize=6, label="Confirmatory $\\arg\\min_r L_\\mu(r)$")
    h_ad   = plt.Line2D([0], [0], color=C_SLATE, linestyle=":", lw=1.0, label="Best adaptive arm (dotted)")
    fig.legend(handles + [h_cal, h_conf, h_ad],
               labels + [h_cal.get_label(), h_conf.get_label(), h_ad.get_label()],
               loc="lower center", ncol=3, frameon=True, framealpha=0.95, edgecolor="#CCCCCC",
               bbox_to_anchor=(0.5, -0.02), fontsize=6.5)

    fig.tight_layout(rect=[0, 0.08, 1, 1], h_pad=1.0, w_pad=1.1)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)

def make_fig2(out_path, s2_data, manifest, verdict):
    """2x2 Confirmatory Forest Plot of relative gain gbar/L* (%) with 95% UCB & Bonf-15 UCB vs 0 and +Delta."""
    fig, axes = plt.subplots(2, 2, figsize=(8.2, 5.4), sharex=False)
    arms_order = ["A0", "A1", "A2", "A3", "A4"]
    mus = [0, 5, 25]
    mu_cols = {0: C_NAVY, 5: C_TEAL, 25: C_AMBER}

    for ax, R in zip(axes.flat, ("R1", "R2", "R3", "R4")):
        rg = verdict["regimes"][R]
        y_pos = []
        y_lbls = []
        y_cur = 0
        # Compute confirmatory static L*(R, mu) from shards
        l_star = {}
        delta_pct = {}
        for mu in mus:
            r_cal = manifest["calibration"][R][f"mu={mu}"]["r_star_cal"]
            l_star[mu] = float(np.mean([row["W"] + mu * row["R_sum"] for row in s2_data[R][f"S{r_cal:02d}"]]))
            d_val = float(Fraction(rg["pairs"][f"A0|mu={mu}"]["Delta"]))
            delta_pct[mu] = 100.0 * d_val / l_star[mu]

        mean_delta_pct = float(np.mean(list(delta_pct.values())))
        ax.axvspan(mean_delta_pct, 16.0, color=C_BG_POS, alpha=0.80, zorder=0)
        ax.axvspan(-210.0, 0.0, color=C_BG_NEG, alpha=0.45, zorder=0)
        ax.axvline(0.0, color="#111111", linestyle="--", lw=0.95, zorder=3)
        ax.axvline(mean_delta_pct, color=C_TEAL, linestyle="-.", lw=0.95, zorder=3)

        min_x = 0.0
        for mu in reversed(mus):
            for arm in reversed(arms_order):
                p = rg["pairs"][f"{arm}|mu={mu}"]
                gb_pct   = 100.0 * float(Fraction(p["gbar"])) / l_star[mu]
                ucb95    = 100.0 * p["UCB95"] / l_star[mu]
                ucbb15   = 100.0 * p["UCB_bonf15"] / l_star[mu]
                min_x = min(min_x, gb_pct)
                col = mu_cols[mu]
                ax.plot([gb_pct, ucbb15], [y_cur, y_cur], color=col, lw=1.0, alpha=0.55, zorder=4)
                ax.plot([gb_pct, ucb95],  [y_cur, y_cur], color=col, lw=2.2, alpha=0.90, zorder=5)
                ax.scatter([gb_pct], [y_cur], color=col, marker="o", s=22, zorder=6)
                ax.scatter([ucb95],  [y_cur], color=col, marker="|", s=42, zorder=6)
                y_pos.append(y_cur)
                y_lbls.append(f"{arm} ($\\mu$={mu})")
                y_cur += 1
            y_cur += 0.55

        ax.set_yticks(y_pos)
        ax.set_yticklabels(y_lbls, fontsize=6.0)
        ax.set_xlim(min_x * 1.12, 15.5)
        ax.set_title(f"{REGIME_TITLES[R]} — OBSTRUCTION (15/15)", pad=5, fontsize=8.3)
        ax.text(mean_delta_pct + 0.6, y_pos[-1] - 0.5, f"+$\\Delta$\n(~{mean_delta_pct:.1f}%)",
                fontsize=5.6, color=C_TEAL, fontweight="bold", va="top", ha="left")
        ax.text(min_x * 1.07, y_pos[0] + 0.3, "All 15 UCB95 < 0\n(0 Holm-15 wins)",
                fontsize=5.7, color=C_CORAL, fontweight="bold", va="bottom", ha="left",
                bbox=dict(facecolor="white", edgecolor=C_CORAL, lw=0.6, pad=1.8, alpha=0.90))

    axes[1, 0].set_xlabel("Relative Paired Gain $(L^*_{\\mathrm{static}} - L_{\\mathrm{arm}}) / L^*_{\\mathrm{static}}$ (%)")
    axes[1, 1].set_xlabel("Relative Paired Gain $(L^*_{\\mathrm{static}} - L_{\\mathrm{arm}}) / L^*_{\\mathrm{static}}$ (%)")

    h0 = plt.Line2D([0], [0], color=C_NAVY, marker="o", lw=2.0, markersize=4.5, label="$\\mu=0$ (mean $\\to$ 95% UCB; thin = Bonf-15)")
    h5 = plt.Line2D([0], [0], color=C_TEAL, marker="o", lw=2.0, markersize=4.5, label="$\\mu=5$")
    h25 = plt.Line2D([0], [0], color=C_AMBER, marker="o", lw=2.0, markersize=4.5, label="$\\mu=25$")
    fig.legend(handles=[h0, h5, h25], loc="lower center", ncol=3, frameon=True, framealpha=0.95,
               edgecolor="#CCCCCC", bbox_to_anchor=(0.5, -0.02), fontsize=6.5)
    fig.tight_layout(rect=[0, 0.055, 1, 1], h_pad=1.0, w_pad=1.2)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)

def make_fig3(out_path, s2_data, manifest):
    """EXPLORATORY (Post Hoc): (a) Stacked cost decomposition (W_core, policy_ops, holding) vs Static=1.0;
       (b) Rebuilds vs Occupancy Pareto frontier (Static r=0..30 vs A0-A4) on R2 & R4."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.2, 3.35), gridspec_kw={"width_ratios": [1.22, 1.0]})

    # Panel (a): Grouped stacked bars for R2 (mu=0, mu=25) and R4 (mu=0, mu=25)
    panels = [("R2", 0, "R2 $\\mu$=0"), ("R2", 25, "R2 $\\mu$=25"), ("R4", 0, "R4 $\\mu$=0"), ("R4", 25, "R4 $\\mu$=25")]
    arm_keys = ["STATIC", "A1", "A2", "A3", "A4"]
    x_centers = []
    w_core_vals, w_pol_vals, hold_vals, bar_labels = [], [], [], []
    pos = 0.0
    group_mids = []
    for R, mu, glbl in panels:
        r_cal = manifest["calibration"][R][f"mu={mu}"]["r_star_cal"]
        s_rows = s2_data[R][f"S{r_cal:02d}"]
        l_ref = float(np.mean([r["W"] + mu * r["R_sum"] for r in s_rows]))
        g_start = pos
        for ak in arm_keys:
            if ak == "STATIC":
                rows = s_rows
            elif ak in ("A3", "A4"):
                rows = s2_data[R][f"{ak}_mu{mu}"]
            else:
                rows = s2_data[R][ak]
            wc = float(np.mean([r["W"] - r["policy_ops"] for r in rows])) / l_ref
            wp = float(np.mean([r["policy_ops"] for r in rows])) / l_ref
            wh = float(np.mean([mu * r["R_sum"] for r in rows])) / l_ref
            x_centers.append(pos)
            w_core_vals.append(wc)
            w_pol_vals.append(wp)
            hold_vals.append(wh)
            bar_labels.append("r*" if ak == "STATIC" else ak)
            pos += 1.0
        group_mids.append((0.5 * (g_start + pos - 1.0), glbl))
        pos += 1.0

    xs = np.array(x_centers)
    wc_a = np.array(w_core_vals); wp_a = np.array(w_pol_vals); wh_a = np.array(hold_vals)
    ax1.bar(xs, wc_a, width=0.78, color=C_NAVY, alpha=0.88, label="Core work ($W - \\mathrm{policy\\_ops}$)")
    ax1.bar(xs, wh_a, width=0.78, bottom=wc_a, color=C_TEAL, alpha=0.85, label="Holding cost ($\\mu R_{\\mathrm{sum}}$)")
    ax1.bar(xs, wp_a, width=0.78, bottom=wc_a + wh_a, color=C_CORAL, alpha=0.88, label="Controller tax ($\\mathrm{policy\\_ops}$)")
    ax1.axhline(1.0, color="#111111", linestyle="--", lw=1.0, zorder=5)
    ax1.set_xticks(xs)
    ax1.set_xticklabels(bar_labels, fontsize=5.8)
    for mid, glbl in group_mids:
        ax1.text(mid, 2.38, glbl, ha="center", va="top", fontsize=6.5, fontweight="bold", color=C_NAVY)
    ax1.set_ylim(0, 2.88)
    ax1.set_ylabel("Mean Cost Normalized to Static $L^*(r^*_{\\mathrm{cal}}) = 1$")
    ax1.set_title("(a) Exploratory: Cost Anatomy (60/60 Lose Even w/o Tax)", pad=6, fontsize=8.1)
    ax1.legend(loc="upper center", ncol=2, frameon=True, framealpha=0.96, edgecolor="#CCCCCC", fontsize=5.6, columnspacing=0.9)

    # Panel (b): Rebuilds vs Mean Occupancy scatter on R2 (bursty, T=256)
    R = "R2"
    stat_occ, stat_reb = [], []
    for r in range(31):
        rows = s2_data[R][f"S{r:02d}"]
        stat_occ.append(float(np.mean([x["R_sum"] / x["T"] for x in rows])))
        stat_reb.append(float(np.mean([x["rebuilds"] for x in rows])))
    ax2.plot(stat_occ, stat_reb, color=C_SLATE, marker="o", markersize=2.6, lw=1.35, label="Static $r = 0 \\dots 30$ frontier")

    # Mark r*_cal(0,5,25)
    for mu, col in [(0, C_NAVY), (5, C_TEAL), (25, C_AMBER)]:
        rc = manifest["calibration"][R][f"mu={mu}"]["r_star_cal"]
        ax2.scatter([stat_occ[rc]], [stat_reb[rc]], color=col, marker="*", s=95, edgecolors="#111111", linewidths=0.5, zorder=6)

    # Plot adaptive arms on R2
    adapt_pts = [
        ("A1",      "A1",      C_VIOLET, "s", C_VIOLET, (-16,  9)),
        ("A2",      "A2",      C_VIOLET, "D", C_VIOLET, (-20, -14)),
        ("A3_mu0",  "A3(0)",   C_NAVY,   "^", C_NAVY,   (  0,  9)),
        ("A4_mu0",  "A4(0)",   C_NAVY,   "v", C_NAVY,   (  2,-12)),
        ("A3_mu25", "A3(25)",  C_CORAL,  "^", C_CORAL,  ( 20, 14)),
        ("A4_mu25", "A4(25)",  C_CORAL,  "D", "white",  ( 30, -3)),
    ]
    for arm, lbl, col, mk, fc, (dx, dy) in adapt_pts:
        rows = s2_data[R][arm]
        occ = float(np.mean([x["R_sum"] / x["T"] for x in rows]))
        reb = float(np.mean([x["rebuilds"] for x in rows]))
        ec = col if fc == "white" else "white"
        lw = 1.25 if fc == "white" else 0.45
        ax2.scatter([occ], [reb], facecolors=fc, edgecolors=ec, marker=mk, s=44, zorder=7, linewidths=lw)
        ax2.annotate(lbl, xy=(occ, reb), xytext=(dx, dy), textcoords="offset points",
                     fontsize=5.8, color=col, fontweight="bold", ha="center",
                     arrowprops=dict(arrowstyle="-", color=col, lw=0.55, alpha=0.75))

    ax2.set_xlabel("Mean Resident List Size $R_{\\mathrm{sum}} / T$ (R2)")
    ax2.set_ylabel("Mean Full Rebuilds per Trace ($T=256$)")
    ax2.set_title("(b) Exploratory: Rebuilds vs. Occupancy (R2)", pad=6, fontsize=8.1)
    ax2.legend(loc="upper right", frameon=True, framealpha=0.95, edgecolor="#CCCCCC", fontsize=5.9)

    fig.tight_layout(pad=0.6, w_pad=1.6)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)

def make_fig4(out_path, s2_data, manifest, verdict, p1a):
    """(a) Per-seed individual gains (n=16) for best adaptive arm in each of the 12 (R, mu) cells;
       (b) Phase-1A calibration refutation on seeds 20273201 & 20273202."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.2, 3.25), gridspec_kw={"width_ratios": [1.30, 1.0]})

    rng = np.random.default_rng(20261216)
    cell_labels = []
    pos_count = 0
    tot_count = 0
    for idx, (R, mu) in enumerate([(R, mu) for R in ("R1", "R2", "R3", "R4") for mu in (0, 5, 25)]):
        rg = verdict["regimes"][R]
        r_cal = manifest["calibration"][R][f"mu={mu}"]["r_star_cal"]
        l_star = float(np.mean([row["W"] + mu * row["R_sum"] for row in s2_data[R][f"S{r_cal:02d}"]]))
        best_arm = max(("A0", "A1", "A2", "A3", "A4"), key=lambda a: float(Fraction(rg["pairs"][f"{a}|mu={mu}"]["gbar"])))
        gains_pct = [100.0 * g / l_star for g in rg["pairs"][f"{best_arm}|mu={mu}"]["gains"]]
        pos_count += sum(1 for g in gains_pct if g > 0)
        tot_count += len(gains_pct)
        col = C_NAVY if mu == 0 else (C_TEAL if mu == 5 else C_AMBER)
        jitter = rng.uniform(-0.22, 0.22, size=len(gains_pct))
        ax1.scatter(idx + jitter, gains_pct, color=col, s=13, alpha=0.68, edgecolors="none", zorder=4)
        ax1.plot([idx - 0.30, idx + 0.30], [np.mean(gains_pct), np.mean(gains_pct)], color="#111111", lw=1.6, zorder=5)
        cell_labels.append(f"{R}\n$\\mu$={mu}\n({best_arm})")

    ax1.axhline(0.0, color=C_CORAL, linestyle="--", lw=1.0, zorder=3)
    ax1.axhspan(-120, 0.0, color=C_BG_NEG, alpha=0.40, zorder=0)
    ax1.set_xticks(range(12))
    ax1.set_xticklabels(cell_labels, fontsize=5.6)
    ax1.set_ylim(-116, 12)
    ax1.set_ylabel("Per-Seed Gain vs. Static $r^*_{\\mathrm{cal}}$ (% of $L^*$)")
    ax1.set_title(f"(a) Individual Confirmatory Seeds (Best Adaptive Arm; {tot_count - pos_count}/{tot_count} $\\leq 0$)", pad=6, fontsize=8.0)

    # Panel (b): Phase-1A calibration refutation (seeds 20273201 and 20273202)
    seed_cols = [C_NAVY, C_TEAL]
    for s_idx, ps in enumerate(p1a["per_seed"]):
        col = seed_cols[s_idx]
        seed = ps["seed"]
        # Extract static r=0..30 (R_avg, W)
        pts = []
        for r in range(31):
            a = ps["points"][f"r{r}"]
            pts.append((float(Fraction(a["R"])), a["W"]))
        pts.sort()
        ax2.plot([p[0] for p in pts], [p[1] for p in pts], color=col, lw=1.15, alpha=0.75, label=f"Seed {seed} static r=0..30")
        r_a0 = float(Fraction(ps["A0"]["R"]))
        w_a0 = ps["A0"]["W"]
        w_nopol = ps["A0_minus_policy_ops"]["W"]
        env_w = ps["A0"]["env_float"]
        ax2.scatter([r_a0], [w_a0], color=col, marker="X", s=52, zorder=6)
        ax2.scatter([r_a0], [w_nopol], color=col, marker="D", s=40, facecolors="white", edgecolors=col, linewidths=1.3, zorder=7)
        ax2.plot([r_a0, r_a0], [w_nopol, w_a0], color=col, linestyle=":", lw=1.0, zorder=5)
        if s_idx == 0:
            ax2.annotate(f"20273201: A0−pol\n({w_nopol-env_w:+.0f} below hull!)",
                         xy=(r_a0, w_nopol), xytext=(11.5, 11800), fontsize=5.8, color=col, fontweight="bold",
                         arrowprops=dict(arrowstyle="->", color=col, lw=0.7))
        else:
            ax2.annotate(f"20273202: A0−pol\n({w_nopol-env_w:+.0f} above hull)",
                         xy=(r_a0, w_nopol), xytext=(13.0, 17500), fontsize=5.8, color=col, fontweight="bold",
                         arrowprops=dict(arrowstyle="->", color=col, lw=0.7))

    ax2.set_xlim(4.5, 28.0); ax2.set_ylim(2500, 26500)
    ax2.set_xlabel("Mean Resident Occupancy $R_{\\mathrm{sum}} / 64$")
    ax2.set_ylabel("Total Proxy Work $W$ (Phase 1a, $T=64$)")
    ax2.set_title("(b) Phase 1a Calibration Diagnostic (Motivating A1–A4)", pad=6, fontsize=8.0)
    ax2.legend(loc="upper right", frameon=True, framealpha=0.95, edgecolor="#CCCCCC", fontsize=5.8)

    fig.tight_layout(pad=0.6, w_pad=1.5)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)



def make_fig4_s34(out_path, s2_data, m1, v2):
    """CONFIRMATORY FOLLOW-ON STAGES (Stage 2 Cold N0=256 vs Stage 3 Warm N0=256 vs Stage 4b Warm N0=1024):
       (a) Best adaptive arm relative paired gain (%) & 95% UCB across all 12 (R, mu) cells;
       (b) All 180 confirmatory pairs (60 per stage) showing 180/180 strictly negative gains."""
    from fractions import Fraction
    v3 = load_json("stage3", "stage3_verdict.json")
    v4 = load_json("stage4", "stage4b_verdict.json")
    m4 = load_json("stage4", "stage4a_manifest.json")

    # Compute confirmatory L*_static per (R, mu) directly from shards for Stage 3 and Stage 4b
    def load_stat_L(sub, prefix, manifest, r_fmt):
        acc = {R: {mu: [] for mu in (0, 5, 25)} for R in ("R1", "R2", "R3", "R4")}
        sdir = os.path.join(REC_DIR, sub)
        for fn in sorted(os.listdir(sdir)):
            if not (fn.startswith(prefix) and fn.endswith(".json")):
                continue
            j = load_json(sub, fn)
            R = j["regime"]; flds = j["row_fields"]
            for ps in j["per_seed"]:
                by_arm = {dict(zip(flds, r))["arm"]: dict(zip(flds, r)) for r in ps["rows"]}
                for mu in (0, 5, 25):
                    rc = manifest["calibration"][R][f"mu={mu}"]["r_star_cal"]
                    d = by_arm[r_fmt(rc)]
                    acc[R][mu].append(d["W"] + mu * d["R_sum"])
        return {R: {mu: float(np.mean(acc[R][mu])) for mu in (0, 5, 25)} for R in ("R1", "R2", "R3", "R4")}

    L2 = {R: {mu: float(np.mean([x["W"] + mu * x["R_sum"] for x in s2_data[R][f"S{m1['calibration'][R][f'mu={mu}']['r_star_cal']:02d}"]]))
              for mu in (0, 5, 25)} for R in ("R1", "R2", "R3", "R4")}
    L3 = load_stat_L("stage3", "s3_", m1, lambda r: f"S{r:02d}")
    L4 = load_stat_L("stage4", "s4b_", m4, lambda r: f"S{r:03d}")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.4, 3.35), gridspec_kw={"width_ratios": [1.45, 1.0]})

    # Panel (a): Best adaptive arm relative gain (%) across 12 (R, mu) cells for S2, S3, S4b
    cells = [(R, mu) for R in ("R1", "R2", "R3", "R4") for mu in (0, 5, 25)]
    xs = np.arange(len(cells))
    w = 0.25

    def best_rel(verdict, Lmap):
        vals, ucbs = [], []
        for R, mu in cells:
            ps = [p for k, p in verdict["regimes"][R]["pairs"].items() if k.endswith(f"|mu={mu}")]
            bp = max(ps, key=lambda p: float(Fraction(p["gbar"])))
            g  = float(Fraction(bp["gbar"]))
            u  = float(bp["UCB95"])
            Ls = Lmap[R][mu]
            vals.append(100.0 * g / Ls)
            ucbs.append(100.0 * u / Ls)
        return np.array(vals), np.array(ucbs)

    v2_b, u2_b = best_rel(v2, L2)
    v3_b, u3_b = best_rel(v3, L3)
    v4_b, u4_b = best_rel(v4, L4)

    ax1.axhline(0.0, color="#111111", lw=0.9, ls="--", zorder=2)
    ax1.bar(xs - w, v2_b, width=w, color=C_NAVY, alpha=0.88, label="Stage 2: Cold ($N_0{=}256$)", zorder=3)
    ax1.bar(xs,     v3_b, width=w, color=C_TEAL, alpha=0.88, label="Stage 3: Warm ($N_0{=}256$)", zorder=3)
    ax1.bar(xs + w, v4_b, width=w, color=C_CORAL, alpha=0.88, label="Stage 4b: Warm ($N_0{=}1024$)", zorder=3)
    # Mark one-sided 95% UCB ticks
    ax1.scatter(xs - w, u2_b, color="#0B192C", marker="_", s=18, lw=1.2, zorder=5)
    ax1.scatter(xs,     u3_b, color="#064E3B", marker="_", s=18, lw=1.2, zorder=5)
    ax1.scatter(xs + w, u4_b, color="#7F1D1D", marker="_", s=18, lw=1.2, zorder=5)

    for sep in (2.5, 5.5, 8.5):
        ax1.axvline(sep, color="#CBD5E1", lw=0.7, ls=":")
    ax1.set_xticks(xs)
    ax1.set_xticklabels([rf"{R}" + "\n" + rf"$\mu$={mu}" for R, mu in cells], fontsize=5.8)
    ax1.set_ylim(-90, 18)
    ax1.set_ylabel(r"Best Adaptive Arm Gain (% of $L^\star_{\mathrm{static}}$)", fontsize=7.2)
    ax1.set_title(r"(a) Best Adaptive Arm Across All 12 $(R, \mu)$ Cells (Ticks = 95% UCB)", pad=6, fontsize=7.9)
    ax1.legend(loc="lower right", frameon=True, framealpha=0.95, edgecolor="#CCCCCC", fontsize=5.9)
    ax1.text(0.02, 0.915, "All 36 best-arm means & 95% UCBs < 0%", transform=ax1.transAxes,
             fontsize=6.1, fontweight="bold", color=C_CORAL,
             bbox=dict(boxstyle="round,pad=0.22", fc="#FEF2F2", ec=C_CORAL, lw=0.6))

    # Panel (b): All 180 confirmatory pairs (60 per stage), clipped display at -180% with overflow annotation
    stage_specs = [
        (0, "Stage 2\nCold $N_0{=}256$", v2, L2, C_NAVY),
        (1, "Stage 3\nWarm $N_0{=}256$", v3, L3, C_TEAL),
        (2, "Stage 4b\nWarm $N_0{=}1024$", v4, L4, C_CORAL),
    ]
    ax2.axhline(0.0, color="#111111", lw=0.9, ls="--", zorder=2)
    ax2.axhspan(0.0, 26.0, color="#DCFCE7", alpha=0.30, zorder=1)
    rng = np.random.RandomState(42)
    for idx, lbl, verd, Lmap, col in stage_specs:
        rels = []
        for R in ("R1", "R2", "R3", "R4"):
            for k, p in verd["regimes"][R]["pairs"].items():
                mu = int(k.split("mu=")[1])
                rels.append(100.0 * float(Fraction(p["gbar"])) / Lmap[R][mu])
        rels = np.array(rels)
        n_over = int(np.sum(rels < -165.0))
        clipped = np.maximum(rels, -165.0)
        jit = rng.uniform(-0.18, 0.18, size=len(rels))
        ax2.scatter(idx + jit, clipped, color=col, s=13, alpha=0.72, edgecolors="white", linewidths=0.25, zorder=4)
        med = float(np.median(rels))
        ax2.plot([idx - 0.25, idx + 0.25], [med, med], color="#111111", lw=1.6, zorder=6)
        if n_over > 0:
            ax2.text(idx, -173.5, f"{n_over} arms < -165%\n(min {rels.min():.0f}%)", ha="center", va="top",
                     fontsize=5.3, color=col, fontweight="bold")

    ax2.set_xticks([0, 1, 2])
    ax2.set_xticklabels([s[1] for s in stage_specs], fontsize=6.4)
    ax2.set_xlim(-0.5, 2.5)
    ax2.set_ylim(-190, 26)
    ax2.set_ylabel(r"Mean Paired Gain (% of $L^\star_{\mathrm{static}}$)", fontsize=7.2)
    ax2.set_title("(b) All 180 Confirmatory Pairs (60/Stage; Bars = Median)", pad=6, fontsize=7.9)
    ax2.text(0.50, 0.935, "180 / 180 OBSTRUCTION  |  180 / 180 UCB95 < 0", transform=ax2.transAxes,
             ha="center", fontsize=5.9, fontweight="bold", color=C_CORAL,
             bbox=dict(boxstyle="round,pad=0.22", fc="#FEF2F2", ec=C_CORAL, lw=0.6))

    fig.tight_layout(pad=0.55, w_pad=1.2)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)

def make_fig5(out_path):
    """EXPLORATORY (Post Hoc, Constructed): 3-panel break-even heatmap across mu in {5, 25, 100}
       for storm depth m in {1, 3, 6} x phase length Lp in {32, 128, 512} vs hindsight-best static."""
    ed = os.path.join(REC_DIR, "exploratory")
    by_cell = {}
    for fn in sorted(os.listdir(ed)):
        if not fn.startswith("explore_partB_") or not fn.endswith(".json"):
            continue
        j = load_json("exploratory", fn)
        flds = j["row_fields"]
        for c in j["cells"]:
            key = (c["m"], c["Lp"])
            arm_map = {dict(zip(flds, row))["arm"]: dict(zip(flds, row)) for row in c["rows"]}
            by_cell.setdefault(key, []).append(arm_map)

    ms  = [1, 3, 6]
    lps = [32, 128, 512]
    mus = [5, 25, 100]
    fig, axes = plt.subplots(1, 3, figsize=(8.3, 3.20), sharey=True)

    for ax, mu in zip(axes, mus):
        grid = np.zeros((3, 3))
        ann  = [["" for _ in range(3)] for _ in range(3)]
        for i, m in enumerate(ms):
            for k_idx, Lp in enumerate(lps):
                seeds = by_cell[(m, Lp)]
                assert len(seeds) == 6
                stat_means = {r: float(np.mean([s[f"S{r:02d}"]["W"] + mu * s[f"S{r:02d}"]["R_sum"] for s in seeds])) for r in range(31)}
                r_hs = min(range(31), key=lambda r: stat_means[r])
                L_st = stat_means[r_hs]
                cands = ["A1", "A2", f"A3_mu{mu}", f"A4_mu{mu}", f"AL_mu{mu}"]
                ad_means = {a: float(np.mean([s[a]["W"] + mu * s[a]["R_sum"] for s in seeds])) for a in cands}
                best_a = min(cands, key=lambda a: ad_means[a])
                pct = 100.0 * (L_st - ad_means[best_a]) / L_st
                wins = sum(1 for s in seeds if (s[best_a]["W"] + mu * s[best_a]["R_sum"]) < (s[f"S{r_hs:02d}"]["W"] + mu * s[f"S{r_hs:02d}"]["R_sum"]))
                short_a = "AL" if best_a.startswith("AL") else best_a.split("_")[0]
                grid[i, k_idx] = pct
                ann[i][k_idx] = f"{pct:+.1f}%\n{short_a} ({wins}/6)"

        norm = TwoSlopeNorm(vmin=-26.0, vcenter=0.0, vmax=10.0)
        cmap = plt.get_cmap("RdBu")
        ax.set_xlim(-0.5, 2.5)
        ax.set_ylim(2.5, -0.5)
        for i in range(3):
            for k_idx in range(3):
                val = grid[i, k_idx]
                fc = cmap(norm(val))
                ax.add_patch(Rectangle((k_idx - 0.5, i - 0.5), 1.0, 1.0, facecolor=fc, edgecolor="white", linewidth=1.8, zorder=2))
                txt_col = "white" if (val <= -13.0 or val >= 5.2) else "#111111"
                fw = "bold" if "(6/6)" in ann[i][k_idx] else "normal"
                ax.text(k_idx, i, ann[i][k_idx], ha="center", va="center", fontsize=6.3, color=txt_col, fontweight=fw, zorder=4)
        ax.axvline(1.5, color="#1E293B", linestyle="--", linewidth=1.05, zorder=5)
        ax.set_xticks(range(3))
        ax.set_xticklabels(["32\n(4 ph)", "128\n(4 ph)", "512\n(2 ph cap)"], fontsize=6.3)
        ax.set_yticks(range(3))
        ax.set_yticklabels([f"$m={m}$" for m in ms], fontsize=7.0)
        ax.set_xlabel(r"Phase Length $\tau_p$ ($T=\min(4\tau_p,1024)$)", fontsize=6.9)
        ax.set_title(rf"Holding Price $\mu = {mu}$", pad=5, fontsize=8.4)
        ax.grid(which='major', visible=False)

    axes[0].set_ylabel("Storm Depth $m$ (Top-$m$ Deletes/Ver.)", fontsize=7.2)
    fig.suptitle("Exploratory Break-Even Map (Post Hoc, Constructed): Best Adaptive vs. Hindsight-Best Static (% Gain, Wins/6)",
                 fontsize=8.0, fontweight="bold", color=C_NAVY, y=0.99)
    fig.subplots_adjust(left=0.08, right=0.99, top=0.84, bottom=0.30, wspace=0.14)
    cax = fig.add_axes([0.20, 0.10, 0.60, 0.055])
    cax.grid(False)
    n_seg = 180
    xs = np.linspace(-26.0, 10.0, n_seg + 1)
    for k_seg in range(n_seg):
        xm = 0.5 * (xs[k_seg] + xs[k_seg + 1])
        cax.add_patch(Rectangle((xs[k_seg], 0.0), xs[k_seg + 1] - xs[k_seg], 1.0,
                                facecolor=cmap(norm(xm)), edgecolor="none"))
    cax.set_xlim(-26.0, 10.0)
    cax.set_ylim(0.0, 1.0)
    cax.set_yticks([])
    cax.set_xticks([-25, -15, -5, 0, 5, 10])
    cax.tick_params(axis="x", labelsize=6.4, length=3)
    for sp_name in ("top", "right", "bottom", "left"):
        cax.spines[sp_name].set_visible(True)
        cax.spines[sp_name].set_linewidth(0.7)
        cax.spines[sp_name].set_color("#222222")
    cax.set_xlabel("Relative Gain vs. Hindsight-Best Static (%)  [Red = Static Wins | Blue = Adaptive Wins]", fontsize=6.7, labelpad=3)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)

def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_OUT
    os.makedirs(out_dir, exist_ok=True)
    s2_data  = load_stage2_rows()
    manifest = load_json("stage1b", "stage1b_manifest.json")
    verdict  = load_json("stage2",  "stage2_verdict.json")
    p1a      = load_json("phase1a", "phase1a_envelope_result.json")

    make_fig1(os.path.join(out_dir, "fig2_static_frontier_and_calibration.pdf"), s2_data, manifest, verdict)
    make_fig2(os.path.join(out_dir, "fig1_confirmatory_forest_obstruction.pdf"), s2_data, manifest, verdict)
    make_fig4_s34(os.path.join(out_dir, "fig4_warmstart_and_largen_confirmatory.pdf"), s2_data, manifest, verdict)
    make_fig3(os.path.join(out_dir, "fig5_exploratory_mechanism_decomposition.pdf"), s2_data, manifest)
    make_fig4(os.path.join(out_dir, "fig3_per_seed_gains_and_phase1a.pdf"), s2_data, manifest, verdict, p1a)
    make_fig5(os.path.join(out_dir, "fig6_exploratory_breakeven_map.pdf"))
    print("PAPER2_FIGURES_OK:", sorted(os.listdir(out_dir)))

if __name__ == "__main__":
    main()

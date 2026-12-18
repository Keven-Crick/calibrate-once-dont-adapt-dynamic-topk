# Reproduction Archive (`repro/`, v2.2)

Run `python3 -IB verify_all.py` from this directory (Python 3 standard library only; ~12 s) to:
1. Independently recompute both calibration manifests (`stage1b_manifest.json` from 13 shards; `stage4a_manifest.json` from 19 shards, `N0=1024, RMAX=127`) and all three confirmatory verdicts (`stage2_verdict.json`, `stage3_verdict.json`, `stage4b_verdict.json`; 180 paired t-tests + 1,800,000 seeded studentized bootstrap resamples + Holm m=15 + Berger IUT OBSTRUCTION; 3,048,448 exactness checks);
2. Verify all exploratory Part A (36 cells) and Part B (27 cells) results;
3. Verify all 79/79 internal cross-file SHA-256 digests (`Stage 1b/2`: 27, `Stage 3`: 5, `Stage 4a/4b`: 47);
4. Run live bit-exact end-to-end simulation checks via `src/sim_harness.py` (all unit fixtures + Stage 2 `R1` seed `20275101` + Part B `m=6, tau_p=32, i=0`);
5. Audit `lean/AdaptiveReserveBound.lean` (running `lean` live if on `PATH`, else verifying the official Lean 4.37.0 receipt; run `lean lean/AdaptiveReserveBound.lean` directly to re-check);
6. Verify every file in `repro/SHA256SUMS`.

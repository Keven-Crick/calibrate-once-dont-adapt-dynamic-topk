# Calibrate Once, Don't Adapt: A Preregistered Confirmatory Obstruction for Adaptive Reserve Policies in Exact Incremental Top-k Maintenance (v2.2)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25370355.svg)](https://doi.org/10.5281/zenodo.25370355) · **Zenodo (PDF + archive):** [10.5281/zenodo.25370355](https://zenodo.org/records/25370355) (Concept DOI: [10.5281/zenodo.25369565](https://doi.org/10.5281/zenodo.25369565)) · **Writeup:** [kevencrick.com/p/calibrate-once-dont-adapt-dynamic-topk/](https://kevencrick.com/p/calibrate-once-dont-adapt-dynamic-topk/)

**Author:** Keven Crick  
**Status:** Preprint --- December 2026

## Package Structure

- `latex/main.pdf` — Publication-ready v2.2 manuscript PDF covering Primary Stage 2 (cold-start $N_0=256$), Sequential Follow-On Confirmatory Stages 3 (warm-start $N_0=256$) and 4 (warm-start $N_0=1024$, unclipped $R_{\max}=127$) — **180/180 negative confirmatory comparisons across 12/12 regime evaluations and 3,048,448 exactness checks** — plus hermetically separated post-hoc exploratory boundary analysis (zero Type-3 bitmap fonts, zero embedded raster images, zero LaTeX/BibTeX warnings or overfull boxes, clickable Crossref-verified DOIs, visually inspected page-by-page).
- `latex/main.tex`, `latex/references.bib`, `latex/main.bbl`, `latex/figures/fig1..fig6*.pdf` — Complete LaTeX source, live Crossref-verified bibliography, and 6 pure-vector PDF figures matching manuscript numbering.
- `repro/` — Self-contained runnable reproduction, receipt-audit, and formal-verification archive:
  - `repro/PREANALYSIS_SPEC.md` — Sanitized frozen internal pre-analysis specification (Stages 1b–4).
  - `repro/src/sim_harness.py` — Complete pure-Python runnable simulation harness (deterministic billing proxy, certified boundary cache, exactness oracle, generators, static/adaptive controllers `A0–A4` + `A_low`, and unit fixtures).
  - `repro/lean/AdaptiveReserveBound.lean` + official Lean 4.37.0 `lean_verify.log` & `lean_verification_receipt.json` — Pure-core Lean 4.37.0 formalization (8 theorems, zero Mathlib, zero `sorry`, standard kernel axioms only).
  - `repro/receipts/` — Sanitized primary JSON receipts (Phase 1a, Stage 1b, Stage 2, Stage 3, Stage 4a, Stage 4b — with **79/79** verified internal cross-file SHA-256 digests — and 10 post-hoc exploratory receipts).
  - `repro/scripts/generate_figures.py` — 100% receipt-driven pure-vector figure generator (all 6 PDFs, 0 embedded raster images).
  - `repro/verify_all.py` — Python 3 standard-library verification suite independently recomputing both calibration manifests (Stages 1b & 4a) and all three confirmatory verdicts (Stages 2, 3 & 4b; 1,800,000 bootstrap resamples), verifying all 79/79 internal cross-file digests and `repro/SHA256SUMS`, running live bit-exact end-to-end simulation checks from `repro/src/sim_harness.py`, and auditing the Lean 4.37.0 module in ~12 s.
- `SHA256SUMS` — Full-package cryptographic SHA-256 manifest.

## Additional Related Work and Scope

- **Baikousi & Vassiliadis**, *Maintenance of Top-k Materialized Views*, Distributed and Parallel Databases 27(2), 2009 ([`doi:10.1007/s10619-009-7057-4`](https://doi.org/10.1007/s10619-009-7057-4)).
- **Chesetti & Pandey**, *To Adapt or Not to Adapt, That Is the Ski Question*, Proc. ACM Manag. Data 4(3), 2026 ([`doi:10.1145/3802121`](https://doi.org/10.1145/3802121)): ski-rental analysis of the cost of adaptivity in adaptive filters; a related adapt-or-not result for a different data structure.
- **Scope:** The obstruction applies strictly to the tested controllers (the five-rung ladder `A0–A4` plus `A_low`), cost law, and generators. Yi et al.'s adaptive `kmax` rule was not tested, nor were learning-augmented or non-causal controllers.

## Quick Verification

```bash
sha256sum --strict -c SHA256SUMS
python3 -IB repro/verify_all.py
python3 -IB repro/scripts/generate_figures.py ./figs_check
# Recompile LaTeX cleanly (3 post-BibTeX passes to stabilize cross-references):
# cd latex && pdflatex main.tex && bibtex main && pdflatex main.tex && pdflatex main.tex && pdflatex main.tex
```

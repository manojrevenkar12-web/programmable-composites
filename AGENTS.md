# AGENTS.md

Instructions for people and coding agents working in this repository.

## Fast feedback

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu   # CPU build is enough
pip install -e ".[api,dev]"
ruff check src tests
pytest -q                     # physics, models, search, lab assistant, data pipeline, API (~30 s)
pcomp lab check               # generated files match reports/dev.json; held-out lock holds
pcomp lab smoke               # one dev seed end to end; the README's claims must hold (~5 min)
pcomp lab dev                 # all dev seeds (~20 min on 2 cores); rewrites reports/ and the README block
cd console && npm ci && npm test && npm run build
```

## Invariants

1. **Nothing unverified leaves the platform.** A design is handed over only after the high-fidelity
   simulation has checked it against every requirement (`pcomp.design.search.platform`, `/design`).
   Surrogate predictions are labelled as predictions, with intervals.
2. **The lab's truth stays in the lab.** Only `src/pcomp/lab` reads `config/lab/`; `pcomp.config.load`
   refuses it, and `tests/test_lab_and_data.py` checks that no product module imports `pcomp.lab`.
3. **Physics first.** Micromechanics, laminate theory and the closed-form estimate are features, not
   competitors: the network learns the correction to them. A change to the physics comes with a test
   against a known solution (`tests/test_physics.py`).
4. **Design rules are hard constraints.** Every layup the code proposes satisfies
   `config/design_rules.yaml` (symmetry, balance, 10% rule, contiguity, outer ±45). Search operators
   repair or reject; they never relax a rule.
5. **The lab assistant proves, it does not guess.** A formulation is declared only after replicate
   specimens meet the spec on average (`confirm_replicates`).
6. **Bad data is quarantined with a reason, model disagreement is only flagged.** The model never
   rejects a measurement.
7. **Settings live in `config/`**: materials, rules, search budget, campaign spec, contracts.
8. **Held-out requirement sets and lab worlds are run once.** `pcomp lab heldout` refuses to run again
   once `reports/heldout.lock` exists. Never tune `config/` to held-out results; if you study them,
   move them to dev and write new held-out sets.
9. **Generated files are not edited by hand**: `reports/*`, `docs/charts/*`, `console/public/data/*`,
   and the README block between the `lab:` markers.

## Conventions

- Python 3.12+, ruff clean, type hints on public functions; units in names (`_mpa`, `_ppm`, `_mm`).
- PyTorch models are deterministic for a seed on one machine (`torch.set_num_threads(1)` in the lab).
  Across PyTorch builds numbers can move slightly; `pcomp lab smoke` checks the claims, not the digits.
- Console: feature folders, theme tokens in `console/src/styles/theme.css`, loading/error/empty states
  on every page, motion tokens in `console/src/shared/motion.ts`.

# SKILLS.md

Repeatable tasks. Each ends with the checks in AGENTS.md passing.

## Add a material (fibre, resin or filler)
1. Add it to `config/materials.yaml` with every field its family has; say where the values come from.
2. Add it to `FIBRES`/`MATRICES`/`FILLERS` in `src/pcomp/surrogate/features.py` and to the API literals.
3. `pytest -q tests/test_physics.py`, then `pcomp lab dev`: the surrogate must still pass its accuracy bar.

## Add a requirement set
1. Add it to `config/specs/dev.yaml` with a one-line note on what the panel is for.
2. Check it is feasible at all: `pcomp lab smoke` prints whether any method met it.
3. Never add to `config/specs/heldout.yaml` after the lock; write a new held-out file instead.

## Replace the simulator with a real solver
1. Implement `simulate(design, panel) -> Performance` against the solver (FE, multiscale).
2. Keep `fidelity="low"` as the cheap estimate the surrogate learns a correction to.
3. Re-run the offline campaign (`offline_campaign` in `config/search.yaml`) and `pcomp lab dev`.

## Add a data contract
1. Add the test type to `config/contracts/tests.yaml`: standards, machines, fields with physical ranges,
   reference coupon.
2. Add a fault to `config/lab/world.yaml` that the new contract should catch, and a test.

## Refresh the console snapshot and screenshots
1. `pcomp lab demo` (writes `console/public/data/`).
2. `cd console && npm run build && CHROME_PATH=... npm run screens`.

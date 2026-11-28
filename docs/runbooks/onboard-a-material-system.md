# Runbook: onboarding a new material system

1. Add the constituents to `config/materials.yaml` (SKILLS.md, "Add a material") and the design rules
   that apply to it.
2. Run the offline simulation campaign and retrain: `pcomp lab smoke` exercises both; for the API delete
   `artifacts/` and restart `pcomp serve` (about a minute on two cores).
3. Check the surrogate's accuracy table in the smoke output: buckling error under 5% and 90% intervals
   holding for 85-95% of outputs. If not, enlarge `offline_campaign` before using it for design.
4. Add one requirement set per real use case to `config/specs/dev.yaml`; never to the held-out file.
5. Add the contracts for any new test type (SKILLS.md, "Add a data contract") before the first results
   arrive.

# Runbook: a design request returns "not met"

1. Look at the closest verified design: `POST /design` with a larger `budget` (80-120).
2. If the closest design misses one requirement by a wide margin, the requirement may be out of reach
   for the material system; check with `/predict` on a hand-made design.
3. Do not relax the uncertainty or verification settings to get an answer (AGENTS.md, invariant 1).

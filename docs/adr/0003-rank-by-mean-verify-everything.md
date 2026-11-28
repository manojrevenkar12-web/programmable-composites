# 0003: Rank candidates by the ensemble's mean, verify everything

Status: accepted, 2026-11-28 (changed after the first dev run)

## Context
The first version ranked candidates by pessimistic values (mean minus 1.645 standard deviations for a
lower bound). That is the right rule when a prediction is handed over unchecked. Here nothing is handed
over unchecked (ADR 0001), so the margin only steers the search towards heavier, safer-looking designs.

## Evidence (dev seeds only)
- First dev run, 20 requests: the pessimistic platform was 5.2% above the lightest design anyone found,
  while the same platform ranking by the mean was 3.0% above. Both met every request with no false claims.
- Follow-up on seeds 1 and 2: ranking by the mean was lighter than or equal to the pessimistic ranking
  on 7 of 8 requests. Spending 2 of every 8 simulations on optimistic, uncertain candidates (exploration)
  did not help on this budget, and a half margin (k = 0.5) was inconsistent.

- Dev run with the decision in place (reports/dev.json): platform 3.2% above best known,
  `platform-pessimistic` 5.4%, `platform-explore` 3.4%; all three met every request without a false claim.

## Decision
`ranking_k: 0` in `config/search.yaml`. The pessimistic and exploring variants stay in the lab as
`platform-pessimistic` and `platform-explore`, so the choice is re-checked on every run. Uncertainty still
matters: the API reports 90% intervals with every prediction, and a surrogate that is trusted without a
check (`surrogate-trusted`) is shown with its false claims.

## Consequences
If verification ever became too expensive to run on every claim, the pessimistic ranking would be the
right default again; that is a configuration change, not a code change.

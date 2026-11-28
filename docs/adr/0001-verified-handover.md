# 0001: Hand over only designs the simulation has checked

Status: accepted, 2026-11-28

## Context
A surrogate is right most of the time. Its errors are not random: an optimiser goes looking for the
places where the surrogate is too optimistic, because that is where designs look lightest. A design
that only the surrogate says meets the requirements becomes a panel that gets built and fails its test.

## Decision
The platform simulates every design before it claims it. A request returns the lightest *simulated*
design that meets every requirement, or says that none did within the budget. The surrogate's
predictions appear in the API only as predictions, with 90% intervals.

## Consequences
- On the dev seeds, trusting the surrogate's optimum without a check produced false claims on a share of
  requests (table in the README). The platform produced none, by construction.
- Each request costs simulations (40 by default). The lab reports this budget next to every result,
  and compares every method on the same budget.

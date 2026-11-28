# 0005: The inverse model proposes; it does not decide

Status: accepted, 2026-11-28

## Context
The posting-level goal is "predict optimal material configurations directly from performance
requirements". A conditional VAE can do that, but with several requirements at once (buckling,
strength, conductivity, CTE) its proposals rarely meet all of them: in the lab it met 5% of requests
on its own.

## Decision
- Designs are represented continuously (materials, fractions, ply count, lamination parameters) and
  decoded to a valid stacking sequence by nearest lamination parameters in a library of rule-satisfying
  stacks. Categories are sampled from the decoder's probabilities to keep proposals diverse.
- Requirements become conditions as "at least the bound plus a margin, and at least typical", because a
  lower bound is not a target.
- The proposals seed the genetic search on the forward ensemble; the simulator decides.

## Consequences
Seeding helps where the feasible region is small (the `platform-no-inverse` ablation is shown in every
report). The inverse model alone is reported honestly as weak.

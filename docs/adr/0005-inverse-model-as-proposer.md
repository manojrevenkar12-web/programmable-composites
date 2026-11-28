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
On the dev seeds seeding helped slightly (`platform-no-inverse` was 4.2% above best known against 3.2%). The inverse model alone is reported honestly as weak.

## Held-out result (2026-11-28, locked)
Seeding did not generalise. On the held-out sets the inverse model alone met none of the
`sensor-window-frame` and `battery-tray-floor` requests, and seeding the search with its proposals cut
the platform to 75% of requests met, against 90% without seeding and 85% for the plain verified
surrogate search. No false claims either way. Next step, on new dev seeds: seed only part of the
population from the inverse model (the rest random or from verified designs), and drop the seeds when
the forward ensemble rates them poorly. The held-out sets cannot be used for that tuning; they move to
dev and new held-out sets get written (AGENTS.md, invariant 8).

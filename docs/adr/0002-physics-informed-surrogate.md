# 0002: The network learns the correction to the physics, not the physics

Status: accepted, 2026-11-28

## Context
Raw encodings (one-hot ply slots, constituent names) make the network rediscover laminate theory and
percolation from a few thousand samples. Load factors also span orders of magnitude, and scale with
1/|N| for a given load direction.

## Decision
- Features: cheap micromechanics (ply moduli, density, matrix conductivity, CTEs), the eight
  lamination parameters, panel geometry, load direction, and the closed-form buckling estimate.
- Targets: log(load factor × |N|), which no longer depends on load magnitude; decoded exactly.
- The raw encoding stays as an ablation (`deep-ensemble-raw-features`, `platform-raw-features`).

## Consequences
On the dev seeds the physics features cut the buckling error from 4.6% to 1.5% and lifted conductivity R²
from 0.94 to 1.00. Encoding costs about 0.6 ms per design here (mostly the closed-form search over
modes), which is most of the surrogate's time; against a real FE solver that is still negligible.

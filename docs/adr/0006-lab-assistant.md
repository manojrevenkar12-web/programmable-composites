# 0006: A lab assistant with a physics prior and a replicate rule

Status: accepted, 2026-11-28

## Context
Formulation work (here: nano-filler loading and dispersion for through-thickness conductivity without
losing interlaminar shear strength) is usually planned one factor at a time or with a full factorial.
Micromechanics predicts the percolation threshold, but real specimens differ: poor dispersion raises the
threshold, long sonication breaks nanotubes, and the real offset is unknown.

## Decision
Gaussian processes for conductivity, ILSS and infusibility, fitted only to the lab's own specimens.
Conductivity is modelled as micromechanics prediction + learned correction. Each day the assistant
proposes three specimens by expected filler saving times P(meets spec), spread apart. It proves a
formulation only when three replicates meet the spec on average. It keeps looking for lighter
formulations and stops when nothing lighter has a 15% chance.

## Consequences
On the dev seeds it proved a formulation in every campaign with 8% more filler than the lightest
possible, against 32% for one-factor-at-a-time and 15% without the physics prior. One-factor-at-a-time
uses far fewer specimens; the trade is filler (cost, viscosity) against specimens (lab days).

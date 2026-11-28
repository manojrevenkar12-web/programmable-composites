# 0004: Deep ensemble with beta-NLL for uncertainty

Status: accepted, 2026-11-28

## Context
Inverse design needs to know where the surrogate is unsure. A heteroscedastic network trained with
plain Gaussian negative log-likelihood learned to call first-ply failure "noisy" instead of fitting
it: on one seed its FPF error was 10% against 4% for a plain MLP.

## Decision
Five members, each predicting mean and log-variance, trained with beta-NLL (beta = 0.5, Seitzer et al.
2022) and early-stopped on the mean's validation error. The predictive variance is the members'
mean variance plus their spread.

## Consequences
FPF error fell to 3.4% (median, dev seeds) with 90% intervals holding for 95% of test outputs. A
Gaussian process on 500 points reached 13% FPF error and was 20x slower per prediction.

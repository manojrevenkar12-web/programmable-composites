"""Composite mechanics: micromechanics, classical laminate theory, plate buckling, ply failure.

This is the stand-in for Airbus's high-fidelity simulations (FE, multiscale). It is exact for what
it models and fast, so the lab can afford thousands of calls; the surrogate's value grows with the
cost of the real solver it replaces.
"""

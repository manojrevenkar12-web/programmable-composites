"""Turning a (design, panel) pair into model inputs, and simulator outputs into model targets.

Physics-informed encoding (the default): cheap micromechanics (ply moduli, density, matrix
conductivity), lamination parameters for the stack, the panel's shape, the load direction, and
the closed-form buckling estimate. The network then learns the correction from hand formula to
Ritz solution instead of the whole physics. The raw encoding (ablation) is one-hot ply slots."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from pcomp import config
from pcomp.physics.buckling import closed_form_buckling
from pcomp.physics.design import ANGLES, Design, Panel, lamination_parameters
from pcomp.physics.laminate import laminate
from pcomp.physics.micro import lamina
from pcomp.physics.simulate import LEARNED, Performance

FIBRES = ("carbon-hs", "carbon-im", "glass-e")
MATRICES = ("epoxy-std", "epoxy-tough")
FILLERS = ("none", "cnt", "gnp")
MAX_HALF = 12


def load_norm(p: Panel) -> float:
    return math.sqrt(p.Nx**2 + p.Ny**2 + p.Nxy**2)


def panel_features(p: Panel) -> list[float]:
    n = load_norm(p) or 1.0
    return [p.a / 1000.0, p.b / 1000.0, math.log(p.a / p.b), p.Nx / n, p.Ny / n, p.Nxy / n]


def _common(d: Design, p: Panel) -> list[float]:
    return ([float(d.fibre == f) for f in FIBRES] + [float(d.matrix == m) for m in MATRICES]
            + [float(d.filler == f) for f in FILLERS]
            + [d.filler_wt / 3.0, d.Vf, d.interface, d.plies / 24.0] + panel_features(p))


def encode(d: Design, p: Panel, mode: str = "physics", mats: dict[str, Any] | None = None) -> np.ndarray:
    m = mats or config.load("materials")
    base = _common(d, p)
    if mode == "raw":
        slots = []
        for i in range(MAX_HALF):
            a = d.half_layup[i] if i < len(d.half_layup) else None
            slots += [float(a == x) for x in ANGLES]
        return np.array(base + slots, dtype=np.float32)
    lam = lamina(d, m)
    lamn = laminate(lam, d.layup, m["ply_thickness_mm"])
    n = load_norm(p) or 1.0
    cf = closed_form_buckling(lamn.D, p.a, p.b, p.Nx / n, p.Ny / n)
    phys = [lam.E1 / 2e5, lam.E2 / 2e4, lam.G12 / 1e4, lam.rho / 2.0, math.log10(max(lam.sigma_matrix, 1e-12)) / 4.0,
            lam.alpha1 * 1e6 / 10.0, lam.alpha2 * 1e6 / 50.0, lam.k1 / 10.0,
            math.log(min(cf, 1e6)) / 10.0 if math.isfinite(cf) else 1.0]
    lp = lamination_parameters(d.half_layup).tolist()
    return np.array(base + phys + lp, dtype=np.float32)


def targets(perf: Performance, p: Panel) -> np.ndarray:
    """Learned outputs. Load factors scale with 1/|N|, so the model learns log(factor * |N|), which no
    longer depends on the load magnitude; decode() undoes it."""
    n = load_norm(p) or 1.0
    vals = []
    for k in LEARNED:
        v = getattr(perf, k)
        if k in ("buckling_factor", "fpf_factor"):
            v = math.log(max(v, 1e-6) * n)
        vals.append(v)
    return np.array(vals, dtype=np.float32)


def decode(y: np.ndarray, p: Panel) -> dict[str, float]:
    n = load_norm(p) or 1.0
    out = {}
    for i, k in enumerate(LEARNED):
        v = float(y[i])
        out[k] = math.exp(v) / n if k in ("buckling_factor", "fpf_factor") else v
    return out

"""One call = one design on one panel: everything the requirements check, at two fidelities."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from pcomp import config
from pcomp.physics.buckling import closed_form_buckling, ritz_buckling
from pcomp.physics.design import Design, Panel
from pcomp.physics.laminate import first_ply_failure, laminate
from pcomp.physics.micro import lamina, through_thickness_conductivity

RITZ_TERMS = 10


@dataclass(frozen=True)
class Performance:
    areal_mass: float  # kg/m2
    cost_index: float  # relative material cost per m2
    thickness_mm: float
    Ex_gpa: float
    Ey_gpa: float
    buckling_factor: float  # multiple of the design load at which the panel buckles
    fpf_factor: float  # multiple of the design load at first-ply failure
    cte_x_ppm: float
    cte_y_ppm: float
    log10_sigma_z: float  # through-thickness electrical conductivity, log10 S/m
    k_x: float  # in-plane thermal conductivity along x, W/(m K)

    def as_dict(self) -> dict[str, float]:
        return {k: (round(float(v), 6) if math.isfinite(v) else float(v)) for k, v in asdict(self).items()}


# Outputs the surrogate learns. Mass, cost and thickness are exact and cheap, so they are computed.
LEARNED = ("buckling_factor", "fpf_factor", "cte_x_ppm", "cte_y_ppm", "log10_sigma_z", "k_x", "Ex_gpa")
EXACT = ("areal_mass", "cost_index", "thickness_mm")


def _materials(mats: dict[str, Any] | None) -> dict[str, Any]:
    return mats or config.load("materials")


def exact_properties(d: Design, mats: dict[str, Any] | None = None) -> dict[str, float]:
    m = _materials(mats)
    lam = lamina(d, m)
    h = d.plies * m["ply_thickness_mm"]
    return {"areal_mass": lam.rho * h, "cost_index": lam.cost * lam.rho * h, "thickness_mm": h}


def simulate(d: Design, p: Panel, mats: dict[str, Any] | None = None, *, fidelity: str = "high") -> Performance:
    m = _materials(mats)
    lam = lamina(d, m)
    lamn = laminate(lam, d.layup, m["ply_thickness_mm"])
    if fidelity == "high":
        buck = ritz_buckling(lamn.D, p.a, p.b, p.Nx, p.Ny, p.Nxy, M=RITZ_TERMS)
    else:
        buck = closed_form_buckling(lamn.D, p.a, p.b, p.Nx, p.Ny)
    fpf = first_ply_failure(lam, lamn, d.layup, np.array([p.Nx, p.Ny, p.Nxy]))
    sigma_z = through_thickness_conductivity(d, lam, m)
    k_x = (lam.k1 * sum(math.cos(math.radians(t)) ** 2 for t in d.layup)
           + lam.k2 * sum(math.sin(math.radians(t)) ** 2 for t in d.layup)) / d.plies
    ex = exact_properties(d, m)
    return Performance(
        areal_mass=ex["areal_mass"], cost_index=ex["cost_index"], thickness_mm=ex["thickness_mm"],
        Ex_gpa=lamn.Ex / 1e3, Ey_gpa=lamn.Ey / 1e3,
        buckling_factor=min(buck, 1e3), fpf_factor=min(fpf, 1e3),
        cte_x_ppm=float(lamn.alpha[0] * 1e6), cte_y_ppm=float(lamn.alpha[1] * 1e6),
        log10_sigma_z=math.log10(max(sigma_z, 1e-12)), k_x=k_x,
    )

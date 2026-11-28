"""Micromechanics: constituents + fibre fraction + interface + filler -> one ply's properties.

Rule of mixtures for fibre-direction properties, Halpin-Tsai for transverse and shear stiffness,
Schapery for thermal expansion, and a percolation law for the conductive filler network."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pcomp import config
from pcomp.physics.design import Design


@dataclass(frozen=True)
class Lamina:
    E1: float  # MPa
    E2: float
    G12: float
    nu12: float
    alpha1: float  # 1/K
    alpha2: float
    k1: float  # W/(m K)
    k2: float
    Xt: float  # MPa
    Xc: float
    Yt: float
    Yc: float
    S: float
    rho: float  # g/cm3
    sigma_matrix: float  # S/m, conductivity of the filled matrix
    cost: float  # relative cost per kg


def _halpin_tsai(pf: float, pm: float, vf: float, xi: float) -> float:
    eta = (pf / pm - 1.0) / (pf / pm + xi)
    return pm * (1.0 + xi * eta * vf) / (1.0 - eta * vf)


def matrix_conductivity(filler: dict[str, Any], w: float, base: float) -> float:
    if w <= filler["wc"]:
        return base
    span = max(3.0 - filler["wc"], 1e-6)
    return base + filler["sigma0"] * ((w - filler["wc"]) / span) ** filler["t"]


def lamina(d: Design, mats: dict[str, Any] | None = None) -> Lamina:
    m = mats or config.load("materials")
    f, mx, fl = m["fibres"][d.fibre], m["matrices"][d.matrix], m["fillers"][d.filler]
    st = m["strength"]
    vf, vm = d.Vf, 1.0 - d.Vf
    w = d.filler_wt if d.filler != "none" else 0.0
    iface = 0.8 + 0.2 * d.interface  # stiffness transfer across the interface
    iface_s = 0.55 + 0.45 * d.interface  # strength is more sensitive than stiffness

    Em = mx["E"] * 1e3 * (1.0 + fl["stiffen_per_wt"] * w)
    num = mx["nu"]
    Gm = Em / (2.0 * (1.0 + num))
    E1f, E2f, G12f = f["E1"] * 1e3, f["E2"] * 1e3, f["G12"] * 1e3

    E1 = vf * E1f + vm * Em
    nu12 = vf * f["nu12"] + vm * num
    E2 = _halpin_tsai(E2f, Em, vf, 2.0) * iface
    G12 = _halpin_tsai(G12f, Gm, vf, 1.0) * iface

    a1f, a2f, am = f["alpha1"] * 1e-6, f["alpha2"] * 1e-6, mx["alpha"] * 1e-6
    alpha1 = (E1f * a1f * vf + Em * am * vm) / E1
    alpha2 = (1 + f["nu12"]) * a2f * vf + (1 + num) * am * vm - alpha1 * nu12

    km = mx["k"] * (1.0 + fl["k_per_wt"] * w)
    k1 = vf * f["k1"] + vm * km
    k2 = 1.0 / (vf / f["k2"] + vm / km)

    Xt = st["Xt_efficiency"] * f["Xt"] * vf
    Xc = st["compression_ratio"][d.fibre] * Xt
    Yt = 0.6 * mx["Xt"] * iface_s
    Yc = st["Yc_over_Yt"] * Yt
    S = 0.75 * mx["S"] * iface_s

    rho = vf * f["rho"] + vm * mx["rho"]
    sigma_m = matrix_conductivity(fl, w, mx["sigma"])
    cost = vf * f["cost"] + vm * (mx["cost"] + fl["cost_per_wt"] * w)
    return Lamina(E1, E2, G12, nu12, alpha1, alpha2, k1, k2, Xt, Xc, Yt, Yc, S, rho, sigma_m, cost)


def through_thickness_conductivity(d: Design, lam: Lamina, mats: dict[str, Any] | None = None) -> float:
    """S/m through the laminate thickness: the filled matrix path plus fibre-to-fibre contact."""
    m = mats or config.load("materials")
    tt = m["through_thickness"]
    contact = tt["contact_sigma"] * (d.Vf / 0.6) ** tt["contact_exponent"] if m["fibres"][d.fibre]["conductive"] else 0.0
    return lam.sigma_matrix * (1.0 - d.Vf) ** 1.5 + contact

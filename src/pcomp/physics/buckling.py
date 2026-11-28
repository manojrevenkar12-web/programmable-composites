"""Buckling of a simply supported laminated plate.

High fidelity: Rayleigh-Ritz with a double sine series, including bending-twisting coupling
(D16, D26) and in-plane shear. Low fidelity: the closed-form specially orthotropic formula that
hand calculations use, which ignores both and is therefore unconservative for real layups."""

from __future__ import annotations

from functools import cache

import numpy as np
from scipy.linalg import eigh


@cache
def _tables(M: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Integrals over [0, pi] scaled to [0, L] by L/pi later: ss, cc and sc between modes 1..M."""
    m = np.arange(1, M + 1)
    mi, pi = np.meshgrid(m, m, indexing="ij")
    ss = np.where(mi == pi, np.pi / 2, 0.0)
    cc = ss.copy()
    with np.errstate(divide="ignore", invalid="ignore"):
        sc = np.where((mi != pi) & ((mi + pi) % 2 == 1), 2.0 * mi / (mi**2 - pi**2), 0.0)
    return ss, cc, sc  # sc[m, p] = integral sin(m t) cos(p t) dt over [0, pi]


def ritz_buckling(D: np.ndarray, a: float, b: float, Nx: float, Ny: float, Nxy: float, M: int = 10) -> float:
    """Smallest positive load factor lambda so that lambda * (Nx, Ny, Nxy) buckles the plate."""
    ss, cc, sc = _tables(M)
    sx, cx, scx = ss * a / np.pi, cc * a / np.pi, sc * a / np.pi
    sy, cy, scy = ss * b / np.pi, cc * b / np.pi, sc * b / np.pi
    k = np.arange(1, M + 1)
    ax, by = k * np.pi / a, k * np.pi / b  # wave numbers

    # index arrays over (m, n) x (p, q)
    m, n = np.meshgrid(np.arange(M), np.arange(M), indexing="ij")
    m, n = m.ravel(), n.ravel()
    I, J = np.meshgrid(np.arange(M * M), np.arange(M * M), indexing="ij")
    mi, ni, pj, qj = m[I], n[I], m[J], n[J]
    am, bn, ap, bq = ax[mi], by[ni], ax[pj], by[qj]
    D11, D12, D22, D66, D16, D26 = D[0, 0], D[0, 1], D[1, 1], D[2, 2], D[0, 2], D[1, 2]

    SS = sx[mi, pj] * sy[ni, qj]
    CC = cx[mi, pj] * cy[ni, qj]
    K = (D11 * am**2 * ap**2 * SS
         + D12 * (am**2 * bq**2 + ap**2 * bn**2) * SS
         + D22 * bn**2 * bq**2 * SS
         + 4 * D66 * am * bn * ap * bq * CC)
    # bending-twisting: w_xx_i * w_xy_j and w_yy_i * w_xy_j, symmetrised
    sxc_ij, syc_ij = scx[mi, pj] * scy[ni, qj], scx[pj, mi] * scy[qj, ni]
    K += 2 * D16 * (-(am**2) * ap * bq * sxc_ij - ap**2 * am * bn * syc_ij)
    K += 2 * D26 * (-(bn**2) * ap * bq * sxc_ij - bq**2 * am * bn * syc_ij)

    G = Nx * am * ap * cx[mi, pj] * sy[ni, qj] + Ny * bn * bq * sx[mi, pj] * cy[ni, qj]
    if Nxy:
        G += Nxy * (am * bq * scx[pj, mi] * scy[ni, qj] + ap * bn * scx[mi, pj] * scy[qj, ni])
    mu = eigh(-G, K, eigvals_only=True)
    top = mu.max()
    return float("inf") if top <= 1e-14 else float(1.0 / top)


def closed_form_buckling(D: np.ndarray, a: float, b: float, Nx: float, Ny: float, modes: int = 8) -> float:
    """Specially orthotropic, biaxial compression only (no D16/D26, no shear): the hand formula."""
    best = float("inf")
    D11, D12, D22, D66 = D[0, 0], D[0, 1], D[1, 1], D[2, 2]
    for m in range(1, modes + 1):
        for n in range(1, modes + 1):
            am, bn = (m * np.pi / a) ** 2, (n * np.pi / b) ** 2
            load = am * (-Nx) + bn * (-Ny)
            if load <= 0:
                continue
            best = min(best, (D11 * am**2 + 2 * (D12 + 2 * D66) * am * bn + D22 * bn**2) / load)
    return float(best)

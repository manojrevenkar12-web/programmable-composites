"""Classical laminate theory: ABD stiffness, laminate CTE, and first-ply failure (Tsai-Wu)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from pcomp.physics.micro import Lamina


@dataclass(frozen=True)
class Laminate:
    A: np.ndarray  # N/mm
    D: np.ndarray  # N mm
    h: float  # mm
    alpha: np.ndarray  # laminate CTE (x, y, xy), 1/K
    Ex: float  # MPa
    Ey: float
    Gxy: float


def q_matrix(l: Lamina) -> np.ndarray:
    nu21 = l.nu12 * l.E2 / l.E1
    den = 1.0 - l.nu12 * nu21
    return np.array([[l.E1 / den, l.nu12 * l.E2 / den, 0.0],
                     [l.nu12 * l.E2 / den, l.E2 / den, 0.0],
                     [0.0, 0.0, l.G12]])


def _T(theta_deg: float) -> tuple[np.ndarray, np.ndarray]:
    t = np.radians(theta_deg)
    c, s = np.cos(t), np.sin(t)
    # stress transformation (global -> material) and strain transformation (engineering shear)
    Ts = np.array([[c * c, s * s, 2 * c * s], [s * s, c * c, -2 * c * s], [-c * s, c * s, c * c - s * s]])
    Te = np.array([[c * c, s * s, c * s], [s * s, c * c, -c * s], [-2 * c * s, 2 * c * s, c * c - s * s]])
    return Ts, Te


def q_bar(Q: np.ndarray, theta_deg: float) -> np.ndarray:
    Ts, Te = _T(theta_deg)
    return np.linalg.inv(Ts) @ Q @ Te


def laminate(lam: Lamina, layup: tuple[int, ...], ply_t: float) -> Laminate:
    Q = q_matrix(lam)
    n = len(layup)
    h = n * ply_t
    z = np.linspace(-h / 2, h / 2, n + 1)
    A = np.zeros((3, 3))
    D = np.zeros((3, 3))
    NT = np.zeros(3)
    a_mat = np.array([lam.alpha1, lam.alpha2, 0.0])
    for k, theta in enumerate(layup):
        Qb = q_bar(Q, theta)
        _, Te = _T(theta)
        a_glob = np.linalg.inv(Te) @ a_mat  # material -> global engineering strains
        dz = z[k + 1] - z[k]
        A += Qb * dz
        D += Qb * (z[k + 1] ** 3 - z[k] ** 3) / 3.0
        NT += Qb @ a_glob * dz
    a_inv = np.linalg.inv(A)
    alpha = a_inv @ NT
    return Laminate(A, D, h, alpha, 1.0 / (h * a_inv[0, 0]), 1.0 / (h * a_inv[1, 1]), 1.0 / (h * a_inv[2, 2]))


def first_ply_failure(lam: Lamina, lamn: Laminate, layup: tuple[int, ...], N: np.ndarray) -> float:
    """Load factor at which the first ply fails under in-plane resultants N (N/mm), by Tsai-Wu."""
    if not np.any(N):
        return float("inf")
    eps = np.linalg.solve(lamn.A, N)
    Q = q_matrix(lam)
    F1 = 1 / lam.Xt - 1 / lam.Xc
    F2 = 1 / lam.Yt - 1 / lam.Yc
    F11, F22, F66 = 1 / (lam.Xt * lam.Xc), 1 / (lam.Yt * lam.Yc), 1 / lam.S**2
    F12 = -0.5 * np.sqrt(F11 * F22)
    best = float("inf")
    for theta in set(layup):
        _, Te = _T(theta)
        s1, s2, t12 = Q @ (Te @ eps)
        a = F11 * s1**2 + F22 * s2**2 + F66 * t12**2 + 2 * F12 * s1 * s2
        b = F1 * s1 + F2 * s2
        if a <= 0 and b <= 0:
            continue
        lam_f = (-b + np.sqrt(b * b + 4 * a)) / (2 * a) if a > 0 else 1.0 / b
        best = min(best, float(lam_f))
    return best

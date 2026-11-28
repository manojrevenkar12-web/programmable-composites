"""Simulation campaigns: random valid designs on random panels, simulated at high fidelity."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

import numpy as np

from pcomp import config
from pcomp.physics.design import Design, Panel, Rules
from pcomp.physics.simulate import simulate
from pcomp.surrogate.features import encode, targets


def random_panel(rng: random.Random) -> Panel:
    mag = rng.uniform(8.0, 80.0)
    nx, ny, nxy = -rng.uniform(0.3, 1.0), rng.uniform(-0.7, 0.15), rng.uniform(-0.6, 0.6)
    s = (nx * nx + ny * ny + nxy * nxy) ** 0.5
    return Panel(a=round(rng.uniform(200, 600), 1), b=round(rng.uniform(150, 400), 1),
                 Nx=mag * nx / s, Ny=mag * ny / s, Nxy=mag * nxy / s)


@dataclass
class Campaign:
    designs: list[Design]
    panels: list[Panel]
    X: dict[str, np.ndarray]  # by encoding mode
    Y: np.ndarray


def run_campaign(n: int, seed: int, *, panels: list[Panel] | None = None, modes: tuple[str, ...] = ("physics", "raw"),
                 mats: dict[str, Any] | None = None) -> Campaign:
    m = mats or config.load("materials")
    rules = Rules()
    rng = random.Random(seed)
    designs, ps, xs, ys = [], [], {k: [] for k in modes}, []
    for i in range(n):
        d = rules.random_design(rng, m)
        p = panels[i % len(panels)] if panels else random_panel(rng)
        perf = simulate(d, p, m)
        designs.append(d)
        ps.append(p)
        for k in modes:
            xs[k].append(encode(d, p, k, m))
        ys.append(targets(perf, p))
    return Campaign(designs, ps, {k: np.stack(v) for k, v in xs.items()}, np.stack(ys))


def append(c: Campaign, d: Design, p: Panel, perf, mats: dict[str, Any] | None = None) -> None:
    m = mats or config.load("materials")
    c.designs.append(d)
    c.panels.append(p)
    for k in c.X:
        c.X[k] = np.vstack([c.X[k], encode(d, p, k, m)[None, :]])
    c.Y = np.vstack([c.Y, targets(perf, p)[None, :]])

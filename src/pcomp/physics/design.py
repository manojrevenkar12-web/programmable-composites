"""A design spans three scales: constituents and interface, ply stack, and the component it goes into."""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from pcomp import config

ANGLES = (0, 45, -45, 90)


@dataclass(frozen=True)
class Design:
    fibre: str
    matrix: str
    filler: str
    filler_wt: float  # weight % of filler in the matrix
    Vf: float  # fibre volume fraction
    interface: float  # fibre-matrix interface quality (sizing), 0.6 poor .. 1.0 ideal
    half_layup: tuple[int, ...]  # outer ply first; the laminate is symmetric about its mid-plane

    @property
    def layup(self) -> tuple[int, ...]:
        return self.half_layup + tuple(reversed(self.half_layup))

    @property
    def plies(self) -> int:
        return 2 * len(self.half_layup)

    def label(self) -> str:
        stack = "/".join(f"{a:+d}" if a in (45, -45) else str(a) for a in self.half_layup)
        if self.filler == "none":
            filler = ""
        elif self.filler_wt < 0.05:
            filler = f" + trace {self.filler} (<0.05%)"
        else:
            filler = f" + {self.filler_wt:.1f}% {self.filler}"
        return f"{self.fibre}/{self.matrix}{filler}, Vf {self.Vf:.2f}, [{stack}]s"


@dataclass(frozen=True)
class Panel:
    """The component: a simply supported flat panel a x b (mm) under in-plane design loads (N/mm,
    compression negative)."""

    a: float
    b: float
    Nx: float
    Ny: float
    Nxy: float


class Rules:
    def __init__(self, settings: dict[str, Any] | None = None):
        s = settings or config.load("design_rules")
        self.min_half, self.max_half = s["half_plies"]["min"], s["half_plies"]["max"]
        self.balanced = bool(s["balanced"])
        self.min_share = float(s["min_share_per_direction"])
        self.max_run = int(s["max_consecutive_same_angle"])
        self.outer = tuple(s["outer_ply_angles"])
        self.ranges = {k: tuple(v) for k, v in s["ranges"].items()}

    def violations(self, half: Sequence[int]) -> list[str]:
        out = []
        n = len(half)
        if not self.min_half <= n <= self.max_half:
            out.append("ply_count")
        if any(a not in ANGLES for a in half):
            out.append("angle")
        if self.balanced and half.count(45) != half.count(-45):
            out.append("unbalanced")
        for group in ((0,), (45, -45), (90,)):
            if sum(half.count(a) for a in group) < math.ceil(self.min_share * n):
                out.append("ten_percent_rule")
                break
        full = tuple(half) + tuple(reversed(half))
        run = 1
        for prev, cur in zip(full, full[1:], strict=False):
            run = run + 1 if cur == prev else 1
            if run > self.max_run:
                out.append("consecutive_plies")
                break
        if half and half[0] not in self.outer:
            out.append("outer_ply")
        return out

    def valid(self, half: Sequence[int]) -> bool:
        return not self.violations(half)

    def random_half(self, rng: random.Random, n: int | None = None) -> tuple[int, ...]:
        for _ in range(2000):
            size = n if n is not None else rng.randint(self.min_half, self.max_half)
            pairs = rng.randint(1, max(1, (size - 2) // 2))
            rest = size - 2 * pairs
            if rest < 2:
                continue
            zeros = rng.randint(1, rest - 1)
            plies = [45, -45] * pairs + [0] * zeros + [90] * (rest - zeros)
            rng.shuffle(plies)
            # put a +-45 on the outside
            idx = next(i for i, a in enumerate(plies) if a in self.outer)
            plies[0], plies[idx] = plies[idx], plies[0]
            half = tuple(plies)
            if self.valid(half):
                return half
        raise RuntimeError("could not sample a valid layup")

    def mutate(self, half: tuple[int, ...], rng: random.Random) -> tuple[int, ...]:
        for _ in range(60):
            plies = list(half)
            op = rng.random()
            if op < 0.35 and len(plies) > 1:  # swap two plies
                i, j = rng.sample(range(len(plies)), 2)
                plies[i], plies[j] = plies[j], plies[i]
            elif op < 0.55:  # 0 <-> 90
                idx = [i for i, a in enumerate(plies) if a in (0, 90)]
                if idx:
                    i = rng.choice(idx)
                    plies[i] = 90 if plies[i] == 0 else 0
            elif op < 0.75 and len(plies) + 2 <= self.max_half:  # add a +-45 pair or two 0/90 plies
                add = [45, -45] if rng.random() < 0.5 else [rng.choice((0, 90)), rng.choice((0, 90))]
                for a in add:
                    plies.insert(rng.randint(1, len(plies)), a)
            elif len(plies) - 2 >= self.min_half:  # remove a +-45 pair or two 0/90 plies
                if rng.random() < 0.5 and 45 in plies[1:] and -45 in plies:
                    plies.remove(-45)
                    plies.pop(len(plies) - 1 - plies[::-1].index(45))
                else:
                    for _ in range(2):
                        idx = [i for i, a in enumerate(plies) if a in (0, 90) and i > 0]
                        if idx:
                            plies.pop(rng.choice(idx))
            cand = tuple(plies)
            if cand != half and self.valid(cand):
                return cand
        return half

    def random_design(self, rng: random.Random, materials: dict[str, Any]) -> Design:
        filler = rng.choice(list(materials["fillers"]))
        lo, hi = self.ranges["filler_wt"]
        return Design(
            fibre=rng.choice(list(materials["fibres"])),
            matrix=rng.choice(list(materials["matrices"])),
            filler=filler,
            filler_wt=0.0 if filler == "none" else round(rng.uniform(lo, hi), 3),
            Vf=round(rng.uniform(*self.ranges["Vf"]), 4),
            interface=round(rng.uniform(*self.ranges["interface"]), 4),
            half_layup=self.random_half(rng),
        )

    def mutate_design(self, d: Design, rng: random.Random, materials: dict[str, Any], scale: float = 1.0) -> Design:
        r = rng.random()
        if r < 0.45:
            return replace(d, half_layup=self.mutate(d.half_layup, rng))
        if r < 0.60:
            lo, hi = self.ranges["Vf"]
            return replace(d, Vf=round(min(hi, max(lo, d.Vf + rng.gauss(0, 0.03 * scale))), 4))
        if r < 0.72:
            lo, hi = self.ranges["interface"]
            return replace(d, interface=round(min(hi, max(lo, d.interface + rng.gauss(0, 0.06 * scale))), 4))
        if r < 0.86:
            lo, hi = self.ranges["filler_wt"]
            if d.filler == "none":
                return replace(d, filler=rng.choice(["cnt", "gnp"]), filler_wt=round(rng.uniform(lo, hi), 3))
            w = d.filler_wt + rng.gauss(0, 0.4 * scale)
            if w <= 0.05:
                return replace(d, filler="none", filler_wt=0.0)
            return replace(d, filler_wt=round(min(hi, w), 3))
        if r < 0.94:
            return replace(d, fibre=rng.choice(list(materials["fibres"])))
        return replace(d, matrix=rng.choice(list(materials["matrices"])))


def lamination_parameters(half: Sequence[int]) -> np.ndarray:
    """In-plane (V1..V4) and bending (W1..W4) lamination parameters of a symmetric laminate.

    They describe a stack's stiffness with 8 numbers in [-1, 1], whatever the ply count, and are
    the physics-informed encoding the surrogate uses (docs/adr/0002)."""
    full = list(half) + list(reversed(half))
    n = len(full)
    z = np.linspace(-1.0, 1.0, n + 1)
    th = np.radians(np.array(full, dtype=float))
    trig = np.stack([np.cos(2 * th), np.sin(2 * th), np.cos(4 * th), np.sin(4 * th)], axis=1)
    w_in = (z[1:] - z[:-1]) / 2.0
    w_bend = (z[1:] ** 3 - z[:-1] ** 3) / 2.0
    return np.concatenate([w_in @ trig, w_bend @ trig])

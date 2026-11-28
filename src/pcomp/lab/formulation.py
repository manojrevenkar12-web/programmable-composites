"""The simulated materials lab: what a specimen really measures."""

from __future__ import annotations

import math
from typing import Any

from pcomp import config
from pcomp.assist.campaign import Formulation, Measurement, physics_prior
from pcomp.lab.rng import rng


class SimLab:
    def __init__(self, world: dict[str, Any], seed: int):
        self.t = world["formulation"]
        self.seed = seed
        self.s = config.load("campaign")
        self.mats = config.load("materials")
        j = rng(seed, "lab-jitter")
        self.offset = self.t["sim_to_lab_offset"] + j.gauss(0, self.t["seed_jitter"])
        self.ilss_base = self.t["ilss_base"] + j.gauss(0, 2 * self.t["seed_jitter"] * 10)
        self.count: dict[Formulation, int] = {}

    # noise-free truth ---------------------------------------------------------------------------
    def true_log_sigma(self, f: Formulation) -> float:
        fl = self.mats["fillers"][f.filler]
        shift = 1.0 + self.t["threshold_shift"][f.filler] * math.exp(-f.dispersion_min / self.t["dispersion_tau_min"])
        wc = fl["wc"] * shift
        b = self.s["base_laminate"]
        vf = b["Vf"]
        base = physics_prior(Formulation(f.filler, 0.0, f.dispersion_min), self.s, self.mats)  # fibre contact only
        if f.filler_wt > wc:
            sig_m = fl["sigma0"] * ((f.filler_wt - wc) / max(3.0 - fl["wc"], 1e-6)) ** fl["t"]
            total = 10 ** base + sig_m * (1 - vf) ** 1.5
        else:
            total = 10 ** base
        val = math.log10(total) + self.offset
        if f.filler == "cnt":
            val -= self.t["cnt_breakage"] * (f.dispersion_min / 60.0) ** 2
        return val

    def true_ilss(self, f: Formulation) -> float:
        agg = self.t["ilss_agglomeration"][f.filler] * f.filler_wt**2 * math.exp(-f.dispersion_min / self.t["ilss_tau_min"])
        return self.ilss_base - agg - self.t["ilss_floor_loss"][f.filler] * f.filler_wt

    def p_processable(self, f: Formulation) -> float:
        visc = self.t["viscosity"][f.filler] * f.filler_wt + 0.004 * f.dispersion_min
        return 1.0 / (1.0 + math.exp(self.t["viscosity_sharpness"] * (visc - self.t["viscosity_limit"])))

    def truly_meets(self, f: Formulation) -> bool:
        spec = self.s["spec"]
        return (self.p_processable(f) >= 0.5 and self.true_log_sigma(f) >= spec["log10_sigma_z"]["min"]
                and self.true_ilss(f) >= spec["ilss_mpa"]["min"])

    # the lab interface ----------------------------------------------------------------------------
    def make(self, batch: list[Formulation]) -> list[Measurement]:
        out = []
        for f in batch:
            i = self.count.get(f, 0)
            self.count[f] = i + 1
            r = rng(self.seed, "specimen", f.filler, f"{f.filler_wt:.3f}", f"{f.dispersion_min:.1f}", i)
            if r.random() > self.p_processable(f):
                out.append(Measurement(f, False, None, None))
                continue
            out.append(Measurement(f, True, self.true_log_sigma(f) + r.gauss(0, self.t["noise_log_sigma"]),
                                   self.true_ilss(f) + r.gauss(0, self.t["noise_ilss"])))
        return out

    def best_possible(self, steps: int = 140) -> Formulation | None:
        """The lightest formulation that truly meets the spec, by brute force on the truth."""
        v = self.s["variables"]
        best = None
        for filler in v["filler"]:
            for i in range(steps + 1):
                w = v["filler_wt"][0] + (v["filler_wt"][1] - v["filler_wt"][0]) * i / steps
                for disp in range(int(v["dispersion_min"][0]), int(v["dispersion_min"][1]) + 1, 1):
                    f = Formulation(filler, round(w, 3), float(disp))
                    if self.truly_meets(f) and (best is None or w < best.filler_wt):
                        best = f
                        break
        return best

"""Formulation campaigns: the lab assistant and the ways labs plan experiments without it.

Every strategy talks to the lab through the same `Lab` interface (make specimens, get
measurements back) and follows the same rule for declaring success: three replicates whose mean
meets the spec. The strategies differ only in which specimens they ask for."""

from __future__ import annotations

import math
import random
import warnings
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import numpy as np
from scipy.stats import norm
from sklearn.exceptions import ConvergenceWarning
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import ConstantKernel, Matern, WhiteKernel

from pcomp import config
from pcomp.physics.design import Design
from pcomp.physics.micro import lamina, through_thickness_conductivity


@dataclass(frozen=True)
class Formulation:
    filler: str
    filler_wt: float
    dispersion_min: float

    def label(self) -> str:
        return f"{self.filler_wt:.2f} wt% {self.filler}, {self.dispersion_min:.0f} min dispersion"


@dataclass(frozen=True)
class Measurement:
    formulation: Formulation
    processable: bool  # False: the resin was too viscous to infuse; nothing was measured
    log10_sigma_z: float | None
    ilss_mpa: float | None


class Lab(Protocol):
    def make(self, batch: list[Formulation]) -> list[Measurement]: ...


@dataclass
class Outcome:
    strategy: str
    declared: Formulation | None
    specimens: int
    failed_specimens: int
    log: list[Measurement] = field(default_factory=list)
    first_confirmed_after: int | None = None  # specimens used when the first formulation was proven


def settings() -> dict[str, Any]:
    return config.load("campaign")


def physics_prior(f: Formulation, s: dict[str, Any] | None = None, mats: dict[str, Any] | None = None) -> float:
    """log10 sigma_z the micromechanics model predicts (it knows nothing about dispersion)."""
    s = s or settings()
    b = s["base_laminate"]
    d = Design(b["fibre"], b["matrix"], f.filler, f.filler_wt, b["Vf"], b["interface"], tuple(b["half_layup"]))
    lam = lamina(d, mats)
    return math.log10(max(through_thickness_conductivity(d, lam, mats), 1e-12))


class _Runner:
    def __init__(self, lab: Lab, s: dict[str, Any]):
        self.lab, self.s = lab, s
        self.log: list[Measurement] = []
        self.first_confirmed: int | None = None

    @property
    def left(self) -> int:
        return self.s["budget"] - len(self.log)

    def make(self, batch: list[Formulation]) -> list[Measurement]:
        batch = batch[: self.left]
        out = self.lab.make(batch) if batch else []
        self.log += out
        return out

    def meets(self, ms: list[Measurement]) -> bool:
        if not ms or not all(m.processable for m in ms):
            return False
        sig = np.mean([m.log10_sigma_z for m in ms])
        ilss = np.mean([m.ilss_mpa for m in ms])
        spec = self.s["spec"]
        return sig >= spec["log10_sigma_z"]["min"] and ilss >= spec["ilss_mpa"]["min"]

    def confirm(self, f: Formulation, already: list[Measurement] | None = None) -> bool:
        """Make replicates (counting any existing measurement of f) and check their mean."""
        have = list(already or [])
        need = self.s["confirm_replicates"] - len(have)
        if need > self.left:
            return False
        if need > 0:
            have += self.make([f] * need)
        ok = self.meets(have)
        if ok and self.first_confirmed is None:
            self.first_confirmed = len(self.log)
        return ok

    def outcome(self, name: str, declared: Formulation | None) -> Outcome:
        return Outcome(name, declared, len(self.log), sum(not m.processable for m in self.log), self.log,
                       self.first_confirmed)


def _single_ok(m: Measurement, s: dict[str, Any]) -> bool:
    spec = s["spec"]
    return m.processable and m.log10_sigma_z >= spec["log10_sigma_z"]["min"] and m.ilss_mpa >= spec["ilss_mpa"]["min"]


def one_factor_at_a_time(lab: Lab, seed: int, s: dict[str, Any] | None = None) -> Outcome:
    """The common lab practice: CNT at a standard dispersion, raise the loading until it conducts,
    then try longer dispersion at that loading."""
    s = s or settings()
    r = _Runner(lab, s)
    for w in (0.5, 1.0, 1.5, 2.0, 2.5, 3.0):
        f = Formulation("cnt", w, 20.0)
        m = r.make([f])
        if m and _single_ok(m[0], s):
            if r.confirm(f, m):
                return r.outcome("one-factor-at-a-time", f)
            for disp in (40.0, 60.0):
                g = Formulation("cnt", w, disp)
                m2 = r.make([g])
                if m2 and _single_ok(m2[0], s) and r.confirm(g, m2):
                    return r.outcome("one-factor-at-a-time", g)
    return r.outcome("one-factor-at-a-time", None)


def full_factorial(lab: Lab, seed: int, s: dict[str, Any] | None = None) -> Outcome:
    """A 2 x 3 x 3 design of experiments, then replicates of the lightest formulation that passed."""
    s = s or settings()
    r = _Runner(lab, s)
    grid = [Formulation(fl, w, d) for fl in ("cnt", "gnp") for w in (1.0, 2.0, 3.0) for d in (10.0, 30.0, 60.0)]
    ms = r.make(grid)
    passed = sorted((m.formulation.filler_wt, m.formulation.label(), m) for m in ms if _single_ok(m, s))
    for _, _, m in passed:
        if r.confirm(m.formulation, [m]):
            return r.outcome("full-factorial", m.formulation)
    return r.outcome("full-factorial", None)


# ------------------------------------------------------------------------------------------------
# Bayesian optimisation: the assistant, with and without the physics prior


def _x(f: Formulation) -> list[float]:
    return [float(f.filler == "cnt"), f.filler_wt / 3.0, f.dispersion_min / 60.0]


def _gp(seed: int) -> GaussianProcessRegressor:
    k = ConstantKernel(1.0, (1e-2, 1e2)) * Matern(length_scale=[0.5, 0.3, 0.4], length_scale_bounds=(0.05, 5.0), nu=2.5) \
        + WhiteKernel(0.02, (1e-4, 1.0))
    return GaussianProcessRegressor(k, normalize_y=True, random_state=seed, n_restarts_optimizer=1)


@dataclass
class Recommendation:
    formulation: Formulation
    p_meets_spec: float
    expected_log10_sigma_z: float
    expected_ilss_mpa: float
    p_processable: float
    reason: str


class Assistant:
    """Gaussian-process models of conductivity, ILSS and processability, fitted to the lab's own
    measurements. With `use_prior`, conductivity is modelled as micromechanics prediction + a
    learned correction, so a handful of specimens is enough to place the percolation threshold."""

    def __init__(self, s: dict[str, Any] | None = None, *, use_prior: bool = True, seed: int = 0):
        self.s, self.use_prior, self.seed = s or settings(), use_prior, seed

    def fit(self, log: list[Measurement]) -> None:
        ok = [m for m in log if m.processable]
        self.n_ok = len(ok)
        X = np.array([_x(m.formulation) for m in log])
        self.proc_x = X
        self.proc_y = np.array([float(m.processable) for m in log])
        if len(ok) >= 2:
            Xo = np.array([_x(m.formulation) for m in ok])
            prior = np.array([physics_prior(m.formulation, self.s) for m in ok]) if self.use_prior else 0.0
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", ConvergenceWarning)
                self.gp_sig = _gp(self.seed).fit(Xo, np.array([m.log10_sigma_z for m in ok]) - prior)
                self.gp_ilss = _gp(self.seed + 1).fit(Xo, np.array([m.ilss_mpa for m in ok]))

    def _processable(self, X: np.ndarray) -> np.ndarray:
        """Nearest-neighbour vote of past infusions, optimistic where nothing was tried."""
        if len(self.proc_x) == 0:
            return np.ones(len(X))
        d = ((X[:, None, :] - self.proc_x[None, :, :]) ** 2).sum(-1)
        w = np.exp(-d / 0.02)
        return (w @ self.proc_y + 0.5) / (w.sum(1) + 0.5)

    def score(self, cands: list[Formulation]) -> list[Recommendation]:
        X = np.array([_x(f) for f in cands])
        spec = self.s["spec"]
        prior = np.array([physics_prior(f, self.s) for f in cands]) if self.use_prior else np.zeros(len(cands))
        ms, ss = self.gp_sig.predict(X, return_std=True)
        mi, si = self.gp_ilss.predict(X, return_std=True)
        ms = ms + prior
        p_sig = norm.sf(spec["log10_sigma_z"]["min"], ms, ss + 1e-9)
        p_ilss = norm.sf(spec["ilss_mpa"]["min"], mi, si + 1e-9)
        p_proc = self._processable(X)
        p = p_sig * p_ilss * p_proc
        return [Recommendation(f, float(p[i]), float(ms[i]), float(mi[i]), float(p_proc[i]),
                               f"P(meets spec) {p[i]:.2f}: conductivity {ms[i]:.2f}±{ss[i]:.2f} log S/m, "
                               f"ILSS {mi[i]:.0f}±{si[i]:.0f} MPa, infusable {p_proc[i]:.2f}")
                for i, f in enumerate(cands)]

    def candidates(self, rng: random.Random) -> list[Formulation]:
        v = self.s["variables"]
        return [Formulation(rng.choice(v["filler"]), round(rng.uniform(*v["filler_wt"]), 2),
                            round(rng.uniform(*v["dispersion_min"]), 0))
                for _ in range(self.s["assistant"]["candidates"])]

    def next_batch(self, recs: list[Recommendation], k: int, best_wt: float | None = None) -> list[Recommendation]:
        """Expected saving in filler weighted by the chance of meeting spec, with spread inside the batch."""
        best_known = best_wt if best_wt is not None else \
            min((r.formulation.filler_wt for r in recs if r.p_meets_spec >= 0.5), default=3.0)
        util = sorted(recs, key=lambda r: (-(r.p_meets_spec * max(best_known - r.formulation.filler_wt, 0) +
                                             0.15 * r.p_meets_spec), r.formulation.label()))
        out: list[Recommendation] = []
        for r in util:
            if all(np.linalg.norm(np.array(_x(r.formulation)) - np.array(_x(o.formulation))) > 0.12 for o in out):
                out.append(r)
            if len(out) == k:
                break
        return out


def bayesian(lab: Lab, seed: int, s: dict[str, Any] | None = None, *, use_prior: bool = True,
             name: str = "assistant") -> Outcome:
    s = s or settings()
    r = _Runner(lab, s)
    rng = random.Random(seed)
    a = Assistant(s, use_prior=use_prior, seed=seed)
    v = s["variables"]
    # space-filling start: both fillers, spread over loading and dispersion
    start = []
    n0 = s["assistant"]["start_points"]
    for i in range(n0):
        w = v["filler_wt"][0] + (v["filler_wt"][1] - v["filler_wt"][0]) * (i + rng.random()) / n0
        start.append(Formulation(v["filler"][i % 2], round(w, 2), round(rng.uniform(*v["dispersion_min"]), 0)))
    r.make(start)
    tried_confirm: set[Formulation] = set()
    best: Formulation | None = None
    stop_p = s["assistant"]["stop_probability"]
    while r.left > 0:
        a.fit(r.log)
        if a.n_ok < 2:
            r.make(a.candidates(rng)[: s["batch"]])
            continue
        limit = best.filler_wt - s["assistant"]["min_improvement_wt"] if best else math.inf
        recs = [x for x in a.score(a.candidates(rng) + [m.formulation for m in r.log if m.processable])
                if x.formulation.filler_wt < limit]
        if not recs or max(x.p_meets_spec for x in recs) < stop_p:
            break  # nothing lighter is likely to pass: stop and save the specimens
        sure = sorted((x for x in recs if x.p_meets_spec >= s["assistant"]["confirm_probability"]
                       and x.formulation not in tried_confirm),
                      key=lambda x: (x.formulation.filler_wt, x.formulation.label()))
        if sure and r.left >= s["confirm_replicates"]:
            f = sure[0].formulation
            tried_confirm.add(f)
            existing = [m for m in r.log if m.formulation == f]
            if r.confirm(f, existing[: s["confirm_replicates"]]):
                best = f
            continue
        batch = a.next_batch(recs, s["batch"], best.filler_wt if best else None)
        if not batch:
            break
        r.make([x.formulation for x in batch])
    return r.outcome(name, best)


STRATEGIES: dict[str, Callable[..., Outcome]] = {
    "one-factor-at-a-time": one_factor_at_a_time,
    "full-factorial": full_factorial,
    "bayesian-no-physics": lambda lab, seed, s=None: bayesian(lab, seed, s, use_prior=False, name="bayesian-no-physics"),
    "assistant": lambda lab, seed, s=None: bayesian(lab, seed, s, use_prior=True, name="assistant"),
}

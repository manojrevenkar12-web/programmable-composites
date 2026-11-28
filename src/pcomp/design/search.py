"""Search methods compared on the same requirement, simulator budget and random seed.

Every method returns the one design it would hand to an engineer (its *claim*). The lab then
checks the claim with the simulator. A claim that does not meet the requirements is a false claim:
in practice a panel that gets built and fails its test."""

from __future__ import annotations

import math
import random
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np

from pcomp import config
from pcomp.design.spec import Spec
from pcomp.physics.design import Design, Rules
from pcomp.physics.simulate import LEARNED, Performance, exact_properties, simulate
from pcomp.surrogate import data as campaign_data
from pcomp.surrogate.cvae import InverseModel, StackLibrary
from pcomp.surrogate.ensemble import Ensemble
from pcomp.surrogate.features import decode, encode, load_norm, targets

INFEASIBLE = 1e3


@dataclass
class Oracle:
    """The high-fidelity simulator behind a call counter and a budget."""

    spec: Spec
    budget: int
    mats: dict[str, Any]
    calls: int = 0
    seen: dict[Design, dict[str, float]] = field(default_factory=dict)

    def __call__(self, d: Design) -> dict[str, float] | None:
        if d in self.seen:
            return self.seen[d]
        if self.calls >= self.budget:
            return None
        self.calls += 1
        perf = simulate(d, self.spec.panel, self.mats).as_dict()
        self.seen[d] = perf
        return perf

    def best_feasible(self) -> tuple[Design | None, dict[str, float] | None]:
        ok = [(p[self.spec.minimise], d.label(), d, p) for d, p in self.seen.items() if self.spec.feasible(p)]
        if not ok:
            return None, None
        _, _, d, p = min(ok, key=lambda t: (t[0], t[1]))
        return d, p


@dataclass
class Context:
    mats: dict[str, Any]
    rules: Rules
    settings: dict[str, Any]
    ensemble: Ensemble | None = None
    ensemble_raw: Ensemble | None = None
    inverse: InverseModel | None = None
    library: StackLibrary | None = None
    campaign: campaign_data.Campaign | None = None


@dataclass
class Result:
    method: str
    claim: Design | None
    verified: bool  # the method itself simulated its claim before handing it over
    sims: int
    seconds: float
    predicted: dict[str, float] | None = None


# ------------------------------------------------------------------------------------------------
# surrogate scoring


class SurrogateScorer:
    def __init__(self, ens: Ensemble, spec: Spec, mats: dict[str, Any], mode: str, k: float):
        self.ens, self.spec, self.mats, self.mode, self.k = ens, spec, mats, mode, k

    def predict(self, designs: Sequence[Design]) -> list[dict[str, float]]:
        X = np.stack([encode(d, self.spec.panel, self.mode, self.mats) for d in designs])
        mu, sd = self.ens.predict(X)
        out = []
        for i, d in enumerate(designs):
            lo, hi, mean = decode(mu[i] - self.k * sd[i], self.spec.panel), decode(mu[i] + self.k * sd[i], self.spec.panel), \
                decode(mu[i], self.spec.panel)
            pess = {}
            for key in LEARNED:
                low_bound, high_bound = self.spec.require.get(key, (None, None))
                pess[key] = lo[key] if low_bound is not None else hi[key] if high_bound is not None else mean[key]
            pess.update(exact_properties(d, self.mats))
            pess["_mean"] = {**mean, **exact_properties(d, self.mats)}
            out.append(pess)
        return out

    def scores(self, designs: Sequence[Design]) -> np.ndarray:
        return np.array([score(self.spec, p) for p in self.predict(designs)])


def score(spec: Spec, perf: dict[str, float]) -> float:
    v = spec.violations(perf)
    return perf[spec.minimise] if not v else INFEASIBLE + 100.0 * sum(v.values())


# ------------------------------------------------------------------------------------------------
# genetic search (used on the surrogate, and on the simulator for the baselines)


def genetic(score_fn: Callable[[list[Design]], np.ndarray], init: list[Design], ctx: Context, rng: random.Random,
            generations: int, population: int, stop: Callable[[], bool] = lambda: False) -> list[tuple[float, Design]]:
    elite_n = max(2, int(population * ctx.settings["ga"]["elite_share"]))
    pop = list(dict.fromkeys(init))[:population]
    while len(pop) < population:
        pop.append(ctx.rules.random_design(rng, ctx.mats))
    scored = sorted(zip(score_fn(pop), pop, strict=True), key=lambda t: (t[0], t[1].label()))
    archive: dict[Design, float] = {d: s for s, d in scored}
    for _ in range(generations):
        if stop():
            break
        elite = [d for _, d in scored[:elite_n]]
        children = []
        while len(children) < population - elite_n:
            a, b = (min(rng.sample(scored, 3), key=lambda t: t[0])[1] for _ in range(2))
            child = replace(a, half_layup=b.half_layup) if rng.random() < 0.3 else a
            child = ctx.rules.mutate_design(child, rng, ctx.mats)
            if rng.random() < 0.3:
                child = ctx.rules.mutate_design(child, rng, ctx.mats)
            if child not in archive and child not in children:
                children.append(child)
        new_scores = score_fn(children)
        for s, d in zip(new_scores, children, strict=True):
            archive[d] = s
        scored = sorted([(archive[d], d) for d in elite] + list(zip(new_scores, children, strict=True)),
                        key=lambda t: (t[0], t[1].label()))[:population]
    return sorted(((s, d) for d, s in archive.items()), key=lambda t: (t[0], t[1].label()))


# ------------------------------------------------------------------------------------------------
# methods


def random_search(spec: Spec, ctx: Context, seed: int, budget: int) -> Result:
    t0, rng = time.perf_counter(), random.Random(seed)
    oracle = Oracle(spec, budget, ctx.mats)
    while oracle.calls < budget:
        oracle(ctx.rules.random_design(rng, ctx.mats))
    d, _ = oracle.best_feasible()
    return Result("random-search", d, True, oracle.calls, time.perf_counter() - t0)


def simulator_ga(spec: Spec, ctx: Context, seed: int, budget: int, name: str = "simulator-ga") -> Result:
    t0, rng = time.perf_counter(), random.Random(seed)
    oracle = Oracle(spec, budget, ctx.mats)

    def fn(ds: list[Design]) -> np.ndarray:
        out = []
        for d in ds:
            p = oracle(d)
            out.append(score(spec, p) if p is not None else math.inf)
        return np.array(out)

    pop = max(6, min(ctx.settings["ga"]["population"], budget // 5))
    genetic(fn, [], ctx, rng, generations=10_000, population=pop, stop=lambda: oracle.calls >= budget)
    d, _ = oracle.best_feasible()
    return Result(name, d, True, oracle.calls, time.perf_counter() - t0)


def _surrogate_ga(spec: Spec, ctx: Context, seed: int, k: float, ens: Ensemble, mode: str,
                  init: list[Design]) -> tuple[SurrogateScorer, list[tuple[float, Design]]]:
    scorer = SurrogateScorer(ens, spec, ctx.mats, mode, k)
    g = ctx.settings["ga"]
    ranked = genetic(scorer.scores, init, ctx, random.Random(seed), g["generations"], g["population"])
    return scorer, ranked


def surrogate_trust(spec: Spec, ctx: Context, seed: int, budget: int) -> Result:
    """Optimise on the surrogate's mean and hand over its best design without simulating it."""
    t0 = time.perf_counter()
    scorer, ranked = _surrogate_ga(spec, ctx, seed, 0.0, ctx.ensemble, "physics", [])
    s, d = ranked[0]
    claim = d if s < INFEASIBLE else None
    pred = scorer.predict([d])[0]["_mean"] if claim else None
    return Result("surrogate-trusted", claim, False, 0, time.perf_counter() - t0, pred)


def surrogate_verify(spec: Spec, ctx: Context, seed: int, budget: int) -> Result:
    """Optimise on the surrogate's mean, then simulate the best distinct candidates."""
    t0 = time.perf_counter()
    _, ranked = _surrogate_ga(spec, ctx, seed, 0.0, ctx.ensemble, "physics", [])
    oracle = Oracle(spec, budget, ctx.mats)
    for _, d in ranked:
        if oracle.calls >= budget:
            break
        oracle(d)
    d, _ = oracle.best_feasible()
    return Result("surrogate-verified", d, True, oracle.calls, time.perf_counter() - t0)


def wanted_from_spec(spec: Spec, ctx: Context, margin: float = 0.15) -> dict[int, float]:
    """Translate requirement bounds into conditions for the inverse model (in target units).

    A lower bound is not a target: asking for exactly the minimum first-ply strength would ask for a
    weak laminate. So a bound becomes "at least the bound plus a margin, and at least typical",
    using the median of the simulation campaign as "typical"."""
    n = load_norm(spec.panel) or 1.0
    median = np.median(ctx.campaign.Y, axis=0)
    wanted: dict[int, float] = {}
    for i, key in enumerate(LEARNED):
        if key not in spec.require:
            continue
        lo, hi = spec.require[key]
        if key in ("buckling_factor", "fpf_factor"):
            wanted[i] = max(math.log((lo or 1.0) * (1 + margin) * n), float(median[i]))
        elif lo is not None and hi is not None:
            wanted[i] = (lo + hi) / 2
        elif lo is not None:
            wanted[i] = max(lo + margin * max(abs(lo), 1.0), float(median[i]))
        else:
            wanted[i] = min(hi - margin * max(abs(hi), 1.0), float(median[i]))
    return wanted


def inverse_only(spec: Spec, ctx: Context, seed: int, budget: int) -> Result:
    """Inverse model proposes; the lightest proposals are simulated."""
    t0 = time.perf_counter()
    cands = ctx.inverse.sample(spec.panel, wanted_from_spec(spec, ctx), ctx.settings["cvae_samples"], ctx.library, seed)
    cands = sorted(set(cands), key=lambda d: (exact_properties(d, ctx.mats)["areal_mass"], d.label()))
    oracle = Oracle(spec, budget, ctx.mats)
    for d in cands:
        if oracle.calls >= budget:
            break
        oracle(d)
    d, _ = oracle.best_feasible()
    return Result("inverse-model", d, True, oracle.calls, time.perf_counter() - t0)


def platform(spec: Spec, ctx: Context, seed: int, budget: int, *, k: float | None = None, mode: str = "physics",
             retrain: bool = True, use_inverse: bool = True, explore: int | None = None,
             name: str = "platform") -> Result:
    """Inverse model seeds a search on the ensemble; each round the best distinct candidates are
    simulated and the ensemble is fine-tuned on them (active learning).

    k > 0 ranks by pessimistic values (mean -/+ k*std); `explore` slots per round go to candidates that
    look best under optimistic values instead. Both are variants measured in the lab; the default ranks
    by the mean, because every claim is simulated before it is handed over (docs/adr/0003)."""
    t0 = time.perf_counter()
    k = ctx.settings["ranking_k"] if k is None else k
    explore = ctx.settings["explore_slots"] if explore is None else explore
    batch = ctx.settings["verify_batch"]
    base = ctx.ensemble if mode == "physics" else ctx.ensemble_raw
    ens = Ensemble(base.s)
    ens.members = [_clone(m) for m in base.members]
    ens.x_mu, ens.x_sd, ens.y_mu, ens.y_sd = base.x_mu, base.x_sd, base.y_mu, base.y_sd
    X, Y = ctx.campaign.X[mode].copy(), ctx.campaign.Y.copy()
    oracle = Oracle(spec, budget, ctx.mats)
    init = ctx.inverse.sample(spec.panel, wanted_from_spec(spec, ctx), ctx.settings["cvae_samples"], ctx.library,
                              seed) if use_inverse else []
    round_ = 0
    while oracle.calls < budget:
        pop = _seed_population(init, oracle, spec, ctx)
        if explore:
            _, ranked = _surrogate_ga(spec, ctx, seed + round_, 0.0, ens, mode, pop)
            _, hopeful = _surrogate_ga(spec, ctx, seed + round_ + 7919, -ctx.settings["uncertainty_k"], ens, mode, pop)
            fresh = [d for _, d in ranked if d not in oracle.seen][: batch - explore]
            fresh += [d for _, d in hopeful if d not in oracle.seen and d not in fresh][:explore]
        else:
            _, ranked = _surrogate_ga(spec, ctx, seed + round_, k, ens, mode, pop)
            fresh = [d for _, d in ranked if d not in oracle.seen][:batch]
        if not fresh:
            break
        new_x, new_y = [], []
        for d in fresh:
            perf = oracle(d)
            if perf is None:
                break
            new_x.append(encode(d, spec.panel, mode, ctx.mats))
            new_y.append(targets(Performance(**perf), spec.panel))
        if retrain and new_x:
            X, Y = np.vstack([X, np.stack(new_x)]), np.vstack([Y, np.stack(new_y)])
            ens.fit(X, Y, warm_start=True, epochs=6)
        round_ += 1
    d, _ = oracle.best_feasible()
    return Result(name, d, True, oracle.calls, time.perf_counter() - t0)


def _seed_population(init: list[Design], oracle: Oracle, spec: Spec, ctx: Context) -> list[Design]:
    verified = sorted(oracle.seen.items(), key=lambda kv: (score(spec, kv[1]), kv[0].label()))
    return [d for d, _ in verified[:16]] + list(dict.fromkeys(init))


def _clone(module):
    import copy

    return copy.deepcopy(module)


METHODS: dict[str, Callable[..., Result]] = {
    "random-search": random_search,
    "simulator-ga": simulator_ga,
    "surrogate-trusted": surrogate_trust,
    "surrogate-verified": surrogate_verify,
    "inverse-model": inverse_only,
    "platform": platform,
    "platform-pessimistic": lambda s, c, seed, b: platform(s, c, seed, b, k=c.settings["uncertainty_k"],
                                                         name="platform-pessimistic"),
    "platform-explore": lambda s, c, seed, b: platform(s, c, seed, b, explore=2, name="platform-explore"),
    "platform-raw-features": lambda s, c, seed, b: platform(s, c, seed, b, mode="raw", name="platform-raw-features"),
    "platform-no-retrain": lambda s, c, seed, b: platform(s, c, seed, b, retrain=False, name="platform-no-retrain"),
    "platform-no-inverse": lambda s, c, seed, b: platform(s, c, seed, b, use_inverse=False, name="platform-no-inverse"),
}


def default_settings() -> dict[str, Any]:
    return config.load("search")

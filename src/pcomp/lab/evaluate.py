"""Runs every experiment of the lab on one seed and scores it against the hidden truth."""

from __future__ import annotations

import math
import statistics
import time
import warnings
from collections import Counter, defaultdict
from typing import Any

import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF, ConstantKernel, WhiteKernel

from pcomp import config
from pcomp.assist import campaign as C
from pcomp.data.validate import validate
from pcomp.design import search as S
from pcomp.design.spec import load_specs
from pcomp.lab.datastream import generate
from pcomp.lab.formulation import SimLab
from pcomp.physics.design import Rules
from pcomp.physics.simulate import LEARNED, exact_properties, simulate
from pcomp.surrogate.cvae import CVAESettings, InverseModel, StackLibrary
from pcomp.surrogate.data import run_campaign
from pcomp.surrogate.ensemble import Ensemble, TrainSettings
from pcomp.surrogate.features import encode

ENSEMBLE = dict(members=5, epochs=300)


# ------------------------------------------------------------------------------------------------
# A. surrogate accuracy


def surrogate_report(train, test, models: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    y = test.Y
    for name, (predict, mode) in models.items():
        t0 = time.perf_counter()
        mu, sd = predict(test.X[mode])
        per_design_us = (time.perf_counter() - t0) / len(y) * 1e6
        err = mu - y
        r2 = 1 - (err**2).mean(0) / y.var(0)
        row = {"r2": {k: round(float(r2[i]), 4) for i, k in enumerate(LEARNED)},
               "buckling_error_pct": round(float(np.median(np.abs(np.exp(err[:, 0]) - 1)) * 100), 2),
               "fpf_error_pct": round(float(np.median(np.abs(np.exp(err[:, 1]) - 1)) * 100), 2),
               "microseconds_per_design": round(per_design_us, 1)}
        if sd is not None:
            row["coverage_90"] = round(float((np.abs(err) <= 1.645 * sd).mean()), 3)
        out[name] = row
    return out


def closed_form_errors(test) -> dict[str, float]:
    """The hand formula's buckling error against the Ritz solution, on the same test designs."""
    errs, unsafe = [], 0
    for d, p in zip(test.designs, test.panels, strict=True):
        hi = simulate(d, p, fidelity="high").buckling_factor
        lo = simulate(d, p, fidelity="low").buckling_factor
        if not (math.isfinite(lo) and hi > 0):
            continue
        errs.append(abs(lo / hi - 1))
        unsafe += lo > hi * 1.05
    return {"buckling_error_pct": round(float(np.median(errs) * 100), 2),
            "unconservative_share": round(unsafe / max(len(errs), 1), 3)}


def _gp_predict(train, mode: str, n: int, seed: int):
    idx = np.random.default_rng(seed).choice(len(train.Y), size=min(n, len(train.Y)), replace=False)
    X, Y = train.X[mode][idx], train.Y[idx]
    mu, sd = X.mean(0), X.std(0) + 1e-6
    ymu, ysd = Y.mean(0), Y.std(0) + 1e-6
    k = ConstantKernel(1.0) * RBF(length_scale=3.0) + WhiteKernel(1e-3)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        gps = [GaussianProcessRegressor(k, random_state=seed).fit((X - mu) / sd, (Y[:, j] - ymu[j]) / ysd[j])
               for j in range(Y.shape[1])]

    def predict(Xt):
        out = [g.predict((Xt - mu) / sd, return_std=True) for g in gps]
        m = np.stack([o[0] for o in out], 1) * ysd + ymu
        s = np.stack([o[1] for o in out], 1) * ysd
        return m, s

    return predict


# ------------------------------------------------------------------------------------------------
# B. inverse design


def design_runs(ctx: S.Context, specs, seed: int) -> dict[str, Any]:
    st = ctx.settings
    rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for spec in specs:
        ref = S.simulator_ga(spec, ctx, 10_000 + seed, st["reference_budget"], name="reference")
        results = {name: fn(spec, ctx, seed, st["online_budget"]) for name, fn in S.METHODS.items()}
        masses = []
        truth = {}
        for name, res in [*results.items(), ("reference", ref)]:
            if res.claim is None:
                truth[name] = None
                continue
            perf = simulate(res.claim, spec.panel, ctx.mats).as_dict()
            ok = spec.feasible(perf)
            truth[name] = (ok, perf[spec.minimise])
            if ok:
                masses.append(perf[spec.minimise])
        best = min(masses) if masses else None
        for name, res in results.items():
            t = truth[name]
            rows[name].append({
                "spec": spec.name, "claimed": t is not None, "feasible": bool(t and t[0]),
                "false_claim": bool(t and not t[0]), "sims": res.sims, "seconds": round(res.seconds, 2),
                "mass_gap_pct": round((t[1] / best - 1) * 100, 2) if t and t[0] and best else None,
                "claim": res.claim.label() if res.claim else None,
            })
    return dict(rows)


# ------------------------------------------------------------------------------------------------
# C. formulation campaign, D. data pipeline


def campaign_runs(world: dict[str, Any], seed: int) -> dict[str, Any]:
    out = {}
    best = SimLab(world, seed).best_possible()
    for name, fn in C.STRATEGIES.items():
        lab = SimLab(world, seed)
        o = fn(lab, seed)
        out[name] = {
            "declared": o.declared.label() if o.declared else None,
            "truly_meets": bool(o.declared and lab.truly_meets(o.declared)),
            "excess_filler_pct": round((o.declared.filler_wt / best.filler_wt - 1) * 100, 1) if o.declared else None,
            "specimens": o.specimens, "failed_specimens": o.failed_specimens,
            "first_confirmed_after": o.first_confirmed_after,
        }
    out["_best_possible"] = best.label() if best else None
    return out


def data_runs(world: dict[str, Any], seed: int) -> dict[str, Any]:
    records, registry, faults = generate(world, seed)
    out = {}
    for level in ("schema", "ranges", "platform"):
        verdicts = {v.record_id: v for v in validate(records, registry, level)}
        caught: Counter[str] = Counter()
        total: Counter[str] = Counter()
        quarantined_clean = flagged_clean = clean = 0
        for rid, fault in faults.items():
            v = verdicts[rid]
            hit = v.status == "quarantined" or bool(v.flags)
            if fault:
                total[fault] += 1
                caught[fault] += hit
            else:
                clean += 1
                quarantined_clean += v.status == "quarantined"
                flagged_clean += bool(v.flags)
        out[level] = {"caught": dict(caught), "faulty": dict(total), "clean": clean,
                      "recall_pct": round(100 * sum(caught.values()) / max(sum(total.values()), 1), 1),
                      "false_quarantine_pct": round(100 * quarantined_clean / max(clean, 1), 2),
                      "flagged_clean_pct": round(100 * flagged_clean / max(clean, 1), 2)}
    return out


# ------------------------------------------------------------------------------------------------


def run_seed(world: dict[str, Any], seed: int, specs_name: str) -> dict[str, Any]:
    t0 = time.perf_counter()
    mats, rules, st = config.load("materials"), Rules(), S.default_settings()
    train = run_campaign(st["offline_campaign"], seed)
    test = run_campaign(600, 50_000 + seed)
    ens = Ensemble(TrainSettings(**ENSEMBLE, seed=seed)).fit(train.X["physics"], train.Y)
    ens_raw = Ensemble(TrainSettings(**ENSEMBLE, seed=seed)).fit(train.X["raw"], train.Y)
    single = Ensemble(TrainSettings(members=1, epochs=300, heteroscedastic=False, seed=seed)).fit(
        train.X["physics"], train.Y)
    gp = _gp_predict(train, "physics", 500, seed)
    sim_ms = _simulator_ms(test)
    surrogates = surrogate_report(train, test, {
        "deep-ensemble": (ens.predict, "physics"),
        "deep-ensemble-raw-features": (ens_raw.predict, "raw"),
        "single-mlp": (lambda X: (single.predict(X)[0], None), "physics"),
        "gaussian-process-500": (gp, "physics"),
    })
    surrogates["closed-form-buckling"] = closed_form_errors(test)
    mass = np.array([exact_properties(d, mats)["areal_mass"] for d in train.designs])
    inverse = InverseModel(CVAESettings(seed=seed)).fit(train.designs, train.panels, train.Y, mass)
    ctx = S.Context(mats, rules, st, ens, ens_raw, inverse, StackLibrary(rules, seed=seed), train)
    design = design_runs(ctx, load_specs(specs_name), seed)
    return {
        "seed": seed,
        "simulator_ms_per_design": round(sim_ms, 3),
        "feature_encoding_us": round(_encode_us(test), 1),
        "surrogates": surrogates,
        "design": design,
        "campaign": campaign_runs(world, seed),
        "data": data_runs(world, seed),
        "seconds": round(time.perf_counter() - t0, 1),
    }


def _simulator_ms(test) -> float:
    t0 = time.perf_counter()
    for d, p in list(zip(test.designs, test.panels, strict=True))[:200]:
        simulate(d, p)
    return (time.perf_counter() - t0) / 200 * 1000


def _encode_us(test) -> float:
    t0 = time.perf_counter()
    for d, p in list(zip(test.designs, test.panels, strict=True))[:200]:
        encode(d, p)
    return (time.perf_counter() - t0) / 200 * 1e6


# ------------------------------------------------------------------------------------------------


def _mean(xs: list[float]) -> float | None:
    xs = [x for x in xs if x is not None]
    return round(statistics.fmean(xs), 3) if xs else None


def aggregate(runs: list[dict[str, Any]]) -> dict[str, Any]:
    names = list(runs[0]["design"])
    design = {}
    for name in names:
        rows = [row for r in runs for row in r["design"][name]]
        design[name] = {
            "requests": len(rows),
            "success_pct": round(100 * sum(r["feasible"] for r in rows) / len(rows), 1),
            "false_claim_pct": round(100 * sum(r["false_claim"] for r in rows) / len(rows), 1),
            "mean_mass_gap_pct": _mean([r["mass_gap_pct"] for r in rows]),
            "simulations_per_request": _mean([r["sims"] for r in rows]),
            "seconds_per_request": _mean([r["seconds"] for r in rows]),
        }
    surrogates = {}
    for name in runs[0]["surrogates"]:
        rows = [r["surrogates"][name] for r in runs]
        agg: dict[str, Any] = {}
        for key in rows[0]:
            if key == "r2":
                agg["r2"] = {k: _mean([row["r2"][k] for row in rows]) for k in rows[0]["r2"]}
            else:
                agg[key] = _mean([row[key] for row in rows])
        surrogates[name] = agg
    campaign = {}
    for name in [k for k in runs[0]["campaign"] if not k.startswith("_")]:
        rows = [r["campaign"][name] for r in runs]
        campaign[name] = {
            "proven_pct": round(100 * sum(r["declared"] is not None for r in rows) / len(rows), 1),
            "false_declaration_pct": round(100 * sum(r["declared"] is not None and not r["truly_meets"] for r in rows)
                                           / len(rows), 1),
            "excess_filler_pct": _mean([r["excess_filler_pct"] for r in rows]),
            "specimens": _mean([r["specimens"] for r in rows]),
            "failed_specimens": _mean([r["failed_specimens"] for r in rows]),
            "first_confirmed_after": _mean([r["first_confirmed_after"] for r in rows]),
        }
    data = {}
    for level in runs[0]["data"]:
        rows = [r["data"][level] for r in runs]
        caught, faulty = Counter(), Counter()
        for row in rows:
            caught.update(row["caught"])
            faulty.update(row["faulty"])
        data[level] = {"recall_pct": round(100 * sum(caught.values()) / max(sum(faulty.values()), 1), 1),
                       "false_quarantine_pct": _mean([row["false_quarantine_pct"] for row in rows]),
                       "flagged_clean_pct": _mean([row["flagged_clean_pct"] for row in rows]),
                       "by_fault": {k: f"{caught[k]}/{faulty[k]}" for k in sorted(faulty)},
                       "faulty_records": sum(faulty.values()), "clean_records": sum(r["clean"] for r in rows)}
    return {
        "seeds": [r["seed"] for r in runs],
        "simulator_ms_per_design": _mean([r["simulator_ms_per_design"] for r in runs]),
        "feature_encoding_us": _mean([r["feature_encoding_us"] for r in runs]),
        "surrogates": surrogates, "design": design, "campaign": campaign, "data": data,
    }

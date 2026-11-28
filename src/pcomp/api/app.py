"""FastAPI app. The model drafts nothing here that is not simulated: design answers are verified."""

from __future__ import annotations

import datetime as dt
import os
import time
from functools import lru_cache
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from pcomp.api.bundle import Bundle, load_or_build
from pcomp.assist.campaign import Assistant, Formulation, Measurement, physics_prior
from pcomp.assist.campaign import settings as campaign_settings
from pcomp.data.validate import Registry, validate
from pcomp.design import search as S
from pcomp.design.spec import Spec, load_specs
from pcomp.physics.design import Design, Panel
from pcomp.physics.simulate import LEARNED, exact_properties, simulate
from pcomp.surrogate.features import decode, encode

app = FastAPI(title="programmable-composites", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])


@lru_cache(maxsize=1)
def bundle() -> Bundle:
    return load_or_build(quick=os.environ.get("PCOMP_QUICK") == "1")


class PanelIn(BaseModel):
    a: float = Field(gt=50, le=2000)
    b: float = Field(gt=50, le=2000)
    Nx: float
    Ny: float
    Nxy: float


class DesignIn(BaseModel):
    fibre: Literal["carbon-hs", "carbon-im", "glass-e"]
    matrix: Literal["epoxy-std", "epoxy-tough"]
    filler: Literal["none", "cnt", "gnp"]
    filler_wt: float = Field(ge=0, le=3)
    Vf: float = Field(ge=0.45, le=0.65)
    interface: float = Field(ge=0.6, le=1.0)
    half_layup: list[int]


class Bound(BaseModel):
    min: float | None = None
    max: float | None = None


class DesignRequest(BaseModel):
    spec: str | None = None
    panel: PanelIn | None = None
    require: dict[str, Bound] | None = None
    budget: int = Field(default=40, ge=8, le=200)
    seed: int = 1


def _design_json(d: Design) -> dict[str, Any]:
    return {"label": d.label(), "fibre": d.fibre, "matrix": d.matrix, "filler": d.filler, "filler_wt": d.filler_wt,
            "Vf": d.Vf, "interface": d.interface, "half_layup": list(d.half_layup), "plies": d.plies}


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "models": bundle().version}


@app.get("/specs")
def specs() -> dict[str, Any]:
    return {"specs": [{"name": s.name, "note": s.note, "panel": s.panel.__dict__,
                       "require": {k: {"min": lo, "max": hi} for k, (lo, hi) in s.require.items()},
                       "minimise": s.minimise} for s in load_specs("dev")]}


@app.post("/design")
def design(req: DesignRequest) -> dict[str, Any]:
    if req.spec:
        found = [s for s in load_specs("dev") if s.name == req.spec]
        if not found:
            raise HTTPException(404, "unknown spec")
        spec = found[0]
    elif req.panel and req.require:
        unknown = set(req.require) - set(LEARNED)
        if unknown:
            raise HTTPException(422, f"cannot require {sorted(unknown)}; allowed: {list(LEARNED)}")
        spec = Spec("custom", "", Panel(**req.panel.model_dump()),
                    {k: (v.min, v.max) for k, v in req.require.items()}, "areal_mass")
    else:
        raise HTTPException(422, "give a spec name, or a panel and requirements")
    ctx = bundle().ctx
    t0 = time.perf_counter()
    res = S.platform(spec, ctx, req.seed, req.budget)
    claim = res.claim
    perf = simulate(claim, spec.panel, ctx.mats).as_dict() if claim else None
    return {"spec": spec.name, "met": claim is not None, "simulations": res.sims,
            "seconds": round(time.perf_counter() - t0, 2),
            "design": _design_json(claim) if claim else None,
            "verified_performance": perf,
            "margins": {k: _margin(perf[k], lo, hi) for k, (lo, hi) in spec.require.items()} if perf else None}


def _margin(v: float, lo: float | None, hi: float | None) -> float:
    m = []
    if lo is not None:
        m.append(v - lo)
    if hi is not None:
        m.append(hi - v)
    return round(min(m), 4)


@app.post("/predict")
def predict(d: DesignIn, p: PanelIn, simulate_too: bool = True) -> dict[str, Any]:
    design_ = Design(d.fibre, d.matrix, d.filler, d.filler_wt, d.Vf, d.interface, tuple(d.half_layup))
    ctx = bundle().ctx
    if not ctx.rules.valid(design_.half_layup):
        raise HTTPException(422, f"layup breaks design rules: {ctx.rules.violations(design_.half_layup)}")
    panel = Panel(**p.model_dump())
    mu, sd = ctx.ensemble.predict(encode(design_, panel)[None, :])
    mean = decode(mu[0], panel)
    lo, hi = decode(mu[0] - 1.645 * sd[0], panel), decode(mu[0] + 1.645 * sd[0], panel)
    out = {"design": _design_json(design_), "exact": exact_properties(design_, ctx.mats),
           "predicted": {k: {"mean": mean[k], "low90": min(lo[k], hi[k]), "high90": max(lo[k], hi[k])} for k in LEARNED}}
    if simulate_too:
        out["simulated"] = simulate(design_, panel, ctx.mats).as_dict()
    return out


class MeasurementIn(BaseModel):
    filler: Literal["cnt", "gnp"]
    filler_wt: float = Field(ge=0, le=3)
    dispersion_min: float = Field(ge=0, le=120)
    processable: bool
    log10_sigma_z: float | None = None
    ilss_mpa: float | None = None


class RecommendRequest(BaseModel):
    measurements: list[MeasurementIn]
    batch: int = Field(default=3, ge=1, le=12)
    seed: int = 0


@app.post("/lab/recommend")
def recommend(req: RecommendRequest) -> dict[str, Any]:
    import random

    log = [Measurement(Formulation(m.filler, m.filler_wt, m.dispersion_min), m.processable, m.log10_sigma_z,
                       m.ilss_mpa) for m in req.measurements]
    if sum(m.processable for m in log) < 2:
        raise HTTPException(422, "need at least two measured (infusable) specimens")
    a = Assistant(seed=req.seed)
    a.fit(log)
    recs = a.score(a.candidates(random.Random(req.seed)))
    batch = a.next_batch(recs, req.batch)
    spec = campaign_settings()["spec"]
    return {"spec": spec, "recommendations": [
        {"formulation": r.formulation.__dict__, "label": r.formulation.label(), "p_meets_spec": round(r.p_meets_spec, 3),
         "expected_log10_sigma_z": round(r.expected_log10_sigma_z, 3), "expected_ilss_mpa": round(r.expected_ilss_mpa, 1),
         "p_processable": round(r.p_processable, 3), "physics_prior_log10_sigma_z": round(physics_prior(r.formulation), 3),
         "reason": r.reason} for r in batch]}


class ValidateRequest(BaseModel):
    records: list[dict[str, Any]]
    batches: dict[str, dict[str, float]]
    calibration_due: dict[str, dt.date]


@app.post("/data/validate")
def data_validate(req: ValidateRequest) -> dict[str, Any]:
    verdicts = validate(req.records, Registry(req.batches, req.calibration_due))
    return {"accepted": sum(v.status == "accepted" for v in verdicts),
            "quarantined": sum(v.status == "quarantined" for v in verdicts),
            "verdicts": [v.__dict__ for v in verdicts]}

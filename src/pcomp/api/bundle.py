"""Models the API serves: a simulation campaign, the deep ensemble, the inverse model and the stack
library. Built once and cached on disk (artifacts/), or built small and fast for tests."""

from __future__ import annotations

import os
import pickle
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from pcomp import config
from pcomp.design import search as S
from pcomp.physics.design import Rules
from pcomp.physics.simulate import exact_properties
from pcomp.surrogate.cvae import CVAESettings, InverseModel, StackLibrary
from pcomp.surrogate.data import run_campaign
from pcomp.surrogate.ensemble import Ensemble, TrainSettings

ARTIFACTS = Path(os.environ.get("PCOMP_ARTIFACTS", Path(__file__).resolve().parents[3] / "artifacts"))


@dataclass
class Bundle:
    ctx: S.Context
    version: str


def build(quick: bool = False, seed: int = 7) -> Bundle:
    mats, rules = config.load("materials"), Rules()
    st = settings(quick)
    n = 400 if quick else st["offline_campaign"]
    camp = run_campaign(n, seed, modes=("physics",))
    ts = TrainSettings(members=2, epochs=40, seed=seed) if quick else TrainSettings(members=5, epochs=300, seed=seed)
    ens = Ensemble(ts).fit(camp.X["physics"], camp.Y)
    mass = np.array([exact_properties(d, mats)["areal_mass"] for d in camp.designs])
    inv = InverseModel(CVAESettings(seed=seed, epochs=20 if quick else 300)).fit(camp.designs, camp.panels, camp.Y,
                                                                                 mass)
    lib = StackLibrary(rules, per_size=80 if quick else 1500, seed=seed)
    ctx = S.Context(mats, rules, st, ens, None, inv, lib, camp)
    return Bundle(ctx, f"{'quick' if quick else 'full'}-{seed}-{n}")


def settings(quick: bool) -> dict:
    st = dict(S.default_settings())
    if quick:
        st["ga"] = {"population": 16, "generations": 3, "elite_share": 0.25}
        st["cvae_samples"] = 24
    return st


def load_or_build(quick: bool = False) -> Bundle:
    """Trained models are cached; settings are always read fresh from config/."""
    path = ARTIFACTS / ("bundle-quick.pkl" if quick else "bundle.pkl")
    if path.exists():
        with path.open("rb") as fh:
            b = pickle.load(fh)
        b.ctx.settings = settings(quick)
        b.ctx.mats = config.load("materials")
        return b
    b = build(quick)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as fh:
        pickle.dump(b, fh)
    return b

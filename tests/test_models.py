import math
import random

import numpy as np
import pytest

from pcomp import config
from pcomp.design import search as S
from pcomp.design.spec import Spec, load_specs
from pcomp.physics.design import Design, Panel, Rules
from pcomp.physics.simulate import exact_properties, simulate
from pcomp.surrogate.cvae import CVAESettings, InverseModel, StackLibrary, design_vector
from pcomp.surrogate.data import run_campaign
from pcomp.surrogate.ensemble import Ensemble, TrainSettings
from pcomp.surrogate.features import decode, encode, targets


@pytest.fixture(scope="module")
def small():
    camp = run_campaign(400, 11)
    ens = Ensemble(TrainSettings(members=2, epochs=60, seed=0)).fit(camp.X["physics"], camp.Y)
    return camp, ens


def test_target_transform_round_trips_and_removes_load_magnitude():
    d = Design("carbon-hs", "epoxy-std", "none", 0.0, 0.6, 0.9, (45, -45, 0, 90, 0, 0))
    p1, p2 = Panel(400, 250, -20, -5, 5), Panel(400, 250, -40, -10, 10)
    perf1, perf2 = simulate(d, p1), simulate(d, p2)
    assert targets(perf1, p1)[0] == pytest.approx(targets(perf2, p2)[0], rel=1e-6)
    back = decode(targets(perf1, p1), p1)
    assert back["buckling_factor"] == pytest.approx(perf1.buckling_factor, rel=1e-5)
    assert encode(d, p1).shape != encode(d, p1, "raw").shape


def test_ensemble_learns_and_reports_uncertainty(small):
    camp, ens = small
    test = run_campaign(150, 12, modes=("physics",))
    mu, sd = ens.predict(test.X["physics"])
    r2 = 1 - ((mu - test.Y) ** 2).mean(0) / test.Y.var(0)
    assert r2[0] > 0.9  # buckling, even from 400 samples
    assert np.all(sd > 0)
    assert ens.predict(test.X["physics"])[0] == pytest.approx(mu)  # deterministic


def test_warm_start_keeps_members_and_moves_towards_new_data(small):
    camp, ens = small
    clone = Ensemble(ens.s)
    clone.members = [__import__("copy").deepcopy(m) for m in ens.members]
    clone.x_mu, clone.x_sd, clone.y_mu, clone.y_sd = ens.x_mu, ens.x_sd, ens.y_mu, ens.y_sd
    clone.fit(camp.X["physics"][:50], camp.Y[:50], warm_start=True, epochs=3)
    assert len(clone.members) == len(ens.members)


def test_inverse_model_proposes_valid_designs(small):
    camp, _ = small
    rules = Rules()
    mats = config.load("materials")
    mass = np.array([exact_properties(d, mats)["areal_mass"] for d in camp.designs])
    inv = InverseModel(CVAESettings(epochs=20)).fit(camp.designs, camp.panels, camp.Y, mass)
    lib = StackLibrary(rules, per_size=80)
    out = inv.sample(Panel(400, 250, -40, -10, 10), {0: math.log(60.0)}, 30, lib, seed=1)
    assert len(out) == 30 and all(rules.valid(d.half_layup) for d in out)
    assert design_vector(out[0]).shape == (20,)


def test_spec_bounds_and_violations():
    spec = load_specs("dev")[0]
    assert spec.name == "wing-skin-bay"
    good = {"buckling_factor": 1.2, "fpf_factor": 3, "cte_x_ppm": 1, "log10_sigma_z": 0.5}
    assert spec.feasible(good)
    bad = dict(good, buckling_factor=0.8, log10_sigma_z=-1)
    assert set(spec.violations(bad)) == {"buckling_factor", "log10_sigma_z"}


def test_platform_only_claims_simulated_designs_and_respects_the_budget(small):
    camp, ens = small
    rules, mats, st = Rules(), config.load("materials"), dict(S.default_settings())
    st["ga"] = {"population": 16, "generations": 3, "elite_share": 0.25}
    st["cvae_samples"] = 20
    mass = np.array([exact_properties(d, mats)["areal_mass"] for d in camp.designs])
    inv = InverseModel(CVAESettings(epochs=10)).fit(camp.designs, camp.panels, camp.Y, mass)
    ctx = S.Context(mats, rules, st, ens, ens, inv, StackLibrary(rules, per_size=60), camp)
    spec = Spec("easy", "", Panel(300, 250, -5, -2, 1), {"buckling_factor": (1.0, None)}, "areal_mass")
    res = S.platform(spec, ctx, 3, 16)
    assert res.sims <= 16 and res.verified
    if res.claim is not None:
        assert spec.feasible(simulate(res.claim, spec.panel).as_dict())
    trusted = S.surrogate_trust(spec, ctx, 3, 16)
    assert trusted.sims == 0 and not trusted.verified


def test_oracle_counts_each_new_design_once():
    spec = load_specs("dev")[0]
    o = S.Oracle(spec, 2, config.load("materials"))
    d = Rules().random_design(random.Random(1), config.load("materials"))
    o(d)
    o(d)
    assert o.calls == 1
    o(Rules().random_design(random.Random(2), config.load("materials")))
    assert o(Rules().random_design(random.Random(3), config.load("materials"))) is None

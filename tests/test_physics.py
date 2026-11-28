import math
import random

import numpy as np
import pytest

from pcomp import config
from pcomp.physics.buckling import closed_form_buckling, ritz_buckling
from pcomp.physics.design import Design, Panel, Rules, lamination_parameters
from pcomp.physics.laminate import first_ply_failure, laminate
from pcomp.physics.micro import lamina, through_thickness_conductivity
from pcomp.physics.simulate import simulate

E, NU, H = 70_000.0, 0.3, 2.0
DV = E * H**3 / (12 * (1 - NU**2))
D_ISO = np.array([[DV, NU * DV, 0], [NU * DV, DV, 0], [0, 0, (1 - NU) / 2 * DV]])


def test_ritz_matches_the_exact_uniaxial_solution():
    exact = 4 * math.pi**2 * DV / 300**2
    assert ritz_buckling(D_ISO, 300, 300, -1, 0, 0) == pytest.approx(exact, rel=1e-9)
    assert closed_form_buckling(D_ISO, 300, 300, -1, 0) == pytest.approx(exact, rel=1e-9)


def test_ritz_shear_buckling_coefficient_of_a_square_plate():
    k = ritz_buckling(D_ISO, 300, 300, 0, 0, 1, M=12) * 300**2 / (math.pi**2 * DV)
    assert k == pytest.approx(9.32, abs=0.05)  # literature: 9.32-9.34


def test_bending_twisting_coupling_lowers_buckling_below_the_hand_formula():
    d = Design("carbon-hs", "epoxy-std", "none", 0.0, 0.6, 0.9, (45, 45, -45, -45, 0, 90))
    lam = lamina(d)
    lamn = laminate(lam, d.layup, 0.125)
    assert abs(lamn.D[0, 2]) > 0
    assert ritz_buckling(lamn.D, 400, 250, -1, 0, 0) < closed_form_buckling(lamn.D, 400, 250, -1, 0)


def test_micromechanics_bounds_and_trends():
    base = Design("carbon-hs", "epoxy-std", "none", 0.0, 0.5, 0.8, (45, -45, 0, 90))
    lo, hi = lamina(base), lamina(Design("carbon-hs", "epoxy-std", "none", 0.0, 0.6, 0.8, (45, -45, 0, 90)))
    assert hi.E1 > lo.E1 and hi.rho > lo.rho  # more fibre: stiffer and denser than epoxy
    assert lo.alpha1 < 1e-6 < lo.alpha2
    weak = lamina(Design("carbon-hs", "epoxy-std", "none", 0.0, 0.5, 0.6, (45, -45, 0, 90)))
    assert weak.Yt < lo.Yt and weak.E2 < lo.E2


def test_percolation_makes_the_matrix_conductive_only_above_threshold():
    mk = lambda w: Design("glass-e", "epoxy-std", "cnt", w, 0.55, 0.8, (45, -45, 0, 90))  # noqa: E731
    below, above = mk(0.2), mk(1.5)
    assert through_thickness_conductivity(below, lamina(below)) < 1e-6
    assert through_thickness_conductivity(above, lamina(above)) > 1.0


def test_quasi_isotropic_laminate_is_isotropic_in_plane_and_ply_failure_scales_linearly():
    d = Design("carbon-hs", "epoxy-std", "none", 0.0, 0.6, 0.9, (45, -45, 0, 90))
    lam = lamina(d)
    lamn = laminate(lam, d.layup, 0.125)
    assert lamn.Ex == pytest.approx(lamn.Ey, rel=1e-6)
    f1 = first_ply_failure(lam, lamn, d.layup, np.array([-10.0, 0, 0]))
    f2 = first_ply_failure(lam, lamn, d.layup, np.array([-20.0, 0, 0]))
    assert f1 == pytest.approx(2 * f2, rel=1e-9)


def test_lamination_parameters_of_a_cross_ply_and_bounds():
    lp = lamination_parameters((0, 90))
    assert lp[0] == pytest.approx(0.0) and lp[2] == pytest.approx(1.0)
    rng = random.Random(3)
    rules = Rules()
    for _ in range(50):
        assert np.all(np.abs(lamination_parameters(rules.random_half(rng))) <= 1 + 1e-9)


def test_design_rules_hold_for_sampled_and_mutated_layups():
    rules, rng, mats = Rules(), random.Random(7), config.load("materials")
    d = rules.random_design(rng, mats)
    for _ in range(300):
        d = rules.mutate_design(d, rng, mats)
        assert rules.valid(d.half_layup), d.half_layup
        assert 0.45 <= d.Vf <= 0.65 and 0.6 <= d.interface <= 1.0 and 0 <= d.filler_wt <= 3.0


@pytest.mark.parametrize("half,why", [((0, 0, 90, 45), "unbalanced"), ((0, 45, -45, 90), "outer_ply"),
                                      ((45, -45, 0, 0, 0), "ten_percent_rule"), ((45, -45, 90), "ply_count")])
def test_design_rule_violations(half, why):
    assert why in Rules().violations(half)


def test_simulation_is_deterministic_and_mass_is_exact():
    d = Design("carbon-im", "epoxy-tough", "gnp", 2.0, 0.58, 0.9, (45, -45, 0, 90, 0, 0))
    p = Panel(400, 250, -40, -10, 10)
    a, b = simulate(d, p), simulate(d, p)
    assert a == b
    assert a.areal_mass == pytest.approx(lamina(d).rho * 12 * 0.125)
    low = simulate(d, p, fidelity="low")
    assert low.fpf_factor == a.fpf_factor and low.buckling_factor != a.buckling_factor

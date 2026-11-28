import re
from pathlib import Path

import pytest

from pcomp import config
from pcomp.assist import campaign as C
from pcomp.assist.campaign import Assistant, Formulation, Measurement
from pcomp.data.validate import validate
from pcomp.lab.datastream import generate
from pcomp.lab.formulation import SimLab
from pcomp.lab.world import load_world

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "pcomp"


@pytest.fixture(scope="module")
def world():
    return load_world("world")


def test_lab_truth_is_hidden_from_product_code():
    with pytest.raises(PermissionError):
        config.load("lab/world")
    offenders = []
    for path in SRC.rglob("*.py"):
        rel = path.relative_to(SRC)
        if rel.parts[0] == "lab":
            continue
        text = path.read_text(encoding="utf-8")
        if re.search(r"pcomp\.lab|config/lab|\"lab\" /", text):
            offenders.append(str(rel))
    assert sorted(offenders) == ["cli.py", "config.py"]  # the lab dispatcher and the guard itself


def test_simulated_lab_is_reproducible_and_noisy(world):
    f = Formulation("cnt", 1.2, 30.0)
    a, b = SimLab(world, 1).make([f, f]), SimLab(world, 1).make([f, f])
    assert a == b
    assert a[0].log10_sigma_z != a[1].log10_sigma_z  # replicates differ


def test_every_strategy_follows_the_replicate_rule(world):
    for name, fn in C.STRATEGIES.items():
        lab = SimLab(world, 2)
        o = fn(lab, 2)
        assert o.specimens <= config.load("campaign")["budget"], name
        if o.declared is not None:
            reps = [m for m in o.log if m.formulation == o.declared]
            assert len(reps) >= 3, name


def test_assistant_recommends_with_probabilities_and_reasons(world):
    lab = SimLab(world, 3)
    log = lab.make([Formulation("cnt", w, 30.0) for w in (0.6, 1.0, 1.4, 2.0)] + [Formulation("gnp", 2.5, 40.0)])
    a = Assistant(seed=0)
    a.fit(log)
    recs = a.score([Formulation("cnt", 1.2, 25.0), Formulation("gnp", 0.4, 10.0)])
    assert recs[0].p_meets_spec > recs[1].p_meets_spec
    assert "P(meets spec)" in recs[0].reason
    batch = a.next_batch(a.score(a.candidates(__import__("random").Random(0))), 3)
    assert len(batch) == 3


def test_unprocessable_specimens_have_no_measurement(world):
    lab = SimLab(world, 1)
    out = lab.make([Formulation("cnt", 3.0, 60.0)] * 6)
    for m in out:
        assert (m.log10_sigma_z is None) == (not m.processable)
    assert isinstance(out[0], Measurement)


def test_pipeline_levels_catch_more_faults_without_rejecting_clean_records(world):
    records, registry, faults = generate(world, 1)
    results = {}
    for level in ("schema", "ranges", "platform"):
        v = {x.record_id: x for x in validate(records, registry, level)}
        caught = sum(1 for rid, f in faults.items() if f and (v[rid].status == "quarantined" or v[rid].flags))
        clean_q = sum(1 for rid, f in faults.items() if not f and v[rid].status == "quarantined")
        results[level] = (caught, clean_q)
    assert results["schema"][0] < results["ranges"][0] < results["platform"][0]
    assert results["platform"][1] <= 0.01 * sum(1 for f in faults.values() if not f)


def test_control_chart_quarantines_a_drifting_machine_day(world):
    records, registry, faults = generate(world, 1)
    drifted = [rid for rid, f in faults.items() if f == "drift"]
    v = {x.record_id: x for x in validate(records, registry)}
    assert drifted and all("control_chart" in v[r].reasons for r in drifted)


def test_model_cross_check_flags_but_does_not_reject():
    from pcomp.data.validate import Registry

    rec = {"record_id": "R1", "specimen_id": "PC26-B001-S001", "batch_id": "B001", "test_type": "cte",
           "standard": "ASTM E831-19", "machine_id": "DIL-01", "test_date": "2026-09-02", "values": {"cte_ppm": 9.0}}
    import datetime as dt

    reg = Registry({"B001": {"cte_ppm": 2.0}}, {"DIL-01": dt.date(2027, 1, 1)})
    (v,) = validate([rec], reg)
    assert v.status == "accepted" and v.flags == ["far_from_model:cte_ppm"]

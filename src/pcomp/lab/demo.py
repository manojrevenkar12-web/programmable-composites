"""Writes the console's snapshot (console/public/data/*.json) from the real code paths.

Design results come from the platform on the dev requirement sets; the lab page replays a campaign
in the simulated lab up to day 4 and asks the assistant for the next batch; the data page validates
the simulated record stream. Hidden fault labels and lab truth are not written."""

from __future__ import annotations

import json
import random
from collections import Counter

from pcomp.api.bundle import load_or_build
from pcomp.assist.campaign import Assistant, Formulation, physics_prior
from pcomp.assist.campaign import settings as campaign_settings
from pcomp.data.validate import validate
from pcomp.design import search as S
from pcomp.design.spec import load_specs
from pcomp.lab.datastream import generate
from pcomp.lab.formulation import SimLab
from pcomp.lab.report import ROOT
from pcomp.lab.world import load_world
from pcomp.physics.simulate import simulate

OUT = ROOT / "console" / "public" / "data"


def _design_json(d):
    return {"label": d.label(), "fibre": d.fibre, "matrix": d.matrix, "filler": d.filler, "filler_wt": d.filler_wt,
            "Vf": d.Vf, "interface": d.interface, "half_layup": list(d.half_layup), "plies": d.plies}


def design_snapshot(methods: dict) -> dict:
    ctx = load_or_build().ctx
    out = []
    for spec in load_specs("dev"):
        res = S.platform(spec, ctx, 1, ctx.settings["online_budget"])
        perf = simulate(res.claim, spec.panel, ctx.mats).as_dict() if res.claim else None
        margins = None
        if perf:
            margins = {}
            for k, (lo, hi) in spec.require.items():
                m = [perf[k] - lo] if lo is not None else []
                m += [hi - perf[k]] if hi is not None else []
                margins[k] = round(min(m), 4)
        out.append({"name": spec.name, "note": spec.note, "panel": spec.panel.__dict__,
                    "require": {k: {"min": lo, "max": hi} for k, (lo, hi) in spec.require.items()},
                    "minimise": spec.minimise,
                    "result": {"met": res.claim is not None, "simulations": res.sims, "seconds": round(res.seconds, 1),
                               "design": _design_json(res.claim) if res.claim else None,
                               "verified_performance": perf, "margins": margins}})
    return {"specs": out, "methods": methods}


def lab_snapshot(seed: int = 4) -> dict:
    s = campaign_settings()
    lab = SimLab(load_world("world"), seed)
    rng = random.Random(seed)
    v = s["variables"]
    first = [Formulation(v["filler"][i % 2], round(0.3 + 2.6 * (i + rng.random()) / 6, 2), float(rng.randint(5, 60)))
             for i in range(6)]
    log = [(1 + i // 3, m) for i, m in enumerate(lab.make(first))]
    a = Assistant(s, seed=seed)
    for day in (3, 4):
        a.fit([m for _, m in log])
        batch = a.next_batch(a.score(a.candidates(rng)), s["batch"])
        log += [(day, m) for m in lab.make([r.formulation for r in batch])]
    a.fit([m for _, m in log])
    recs = a.next_batch(a.score(a.candidates(rng)), s["batch"])
    prior = [{"filler": f, "filler_wt": round(w / 20, 2), "log10_sigma_z": round(physics_prior(Formulation(f, w / 20, 30)), 3)}
             for f in ("cnt", "gnp") for w in range(0, 61)]
    return {"spec": s["spec"],
            "log": [{**m.formulation.__dict__, "processable": m.processable, "log10_sigma_z": m.log10_sigma_z,
                     "ilss_mpa": m.ilss_mpa, "day": day} for day, m in log],
            "recommendations": [{"label": r.formulation.label(), "formulation": r.formulation.__dict__,
                                 "p_meets_spec": round(r.p_meets_spec, 3), "expected_log10_sigma_z": round(r.expected_log10_sigma_z, 3),
                                 "expected_ilss_mpa": round(r.expected_ilss_mpa, 1), "p_processable": round(r.p_processable, 3),
                                 "physics_prior_log10_sigma_z": round(physics_prior(r.formulation), 3), "reason": r.reason}
                                for r in recs],
            "prior": prior}


def data_snapshot(seed: int = 1) -> dict:
    records, registry, _faults = generate(load_world("world"), seed)  # fault labels stay here
    by_id = {r["record_id"]: r for r in records}
    verdicts = validate(records, registry)
    items = []
    for v in verdicts:
        if v.status == "quarantined" or v.flags:
            r = by_id[v.record_id]
            items.append({"record_id": v.record_id, "specimen_id": r["specimen_id"], "test_type": r["test_type"],
                          "machine_id": r["machine_id"], "test_date": r["test_date"], "values": r["values"],
                          "reasons": v.reasons, "flags": v.flags, "status": v.status})
    return {"accepted": sum(v.status == "accepted" for v in verdicts),
            "quarantined": sum(v.status == "quarantined" for v in verdicts),
            "flagged": sum(bool(v.flags) for v in verdicts),
            "reasons": dict(Counter(r for v in verdicts for r in v.reasons)), "items": items}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    results = json.loads((ROOT / "reports" / "dev.json").read_text(encoding="utf-8"))
    results.pop("per_seed", None)
    heldout_path = ROOT / "reports" / "heldout.json"
    if heldout_path.exists():
        results["heldout_design"] = json.loads(heldout_path.read_text(encoding="utf-8"))["design"]
    snap = {"design.json": design_snapshot(results["design"]), "lab.json": lab_snapshot(), "data.json": data_snapshot(),
            "results.json": results}
    for name, data in snap.items():
        (OUT / name).write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"console/public/data/{name}")
    return 0

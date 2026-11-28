"""The simulated stream of lab test records, with hidden faults the pipeline has to catch."""

from __future__ import annotations

import datetime as dt
import math
import random
from typing import Any

from pcomp import config
from pcomp.data.validate import Registry
from pcomp.lab.rng import rng
from pcomp.physics.design import Panel, Rules
from pcomp.physics.simulate import simulate

TESTS = {
    "tensile_0": ("UTM-01", "UTM-02"),
    "sbs_ilss": ("SBS-01",),
    "cte": ("DIL-01",),
    "conductivity": ("FPP-01",),
}
START = dt.date(2026, 9, 1)
DAYS = 40
COUPON = Panel(250, 25, -10, 0, 0)


def generate(world: dict[str, Any], seed: int) -> tuple[list[dict[str, Any]], Registry, dict[str, str | None]]:
    """Records, the registry the lab keeps, and the hidden fault label of every result record."""
    d_cfg = world["data"]
    contracts = config.load("contracts/tests")
    mats = config.load("materials")
    r = rng(seed, "datastream")
    rules = Rules()
    batches: dict[str, dict[str, float]] = {}
    truth_props: dict[str, dict[str, float]] = {}
    for i in range(30):
        bid = f"B{i + 1:03d}"
        d = rules.random_design(random.Random(r.random()), mats)
        perf = simulate(d, COUPON, mats)
        strain = 0.021 if d.fibre == "glass-e" else 0.0125
        pred = {"modulus_gpa": perf.Ex_gpa, "cte_ppm": perf.cte_x_ppm, "log10_sigma": perf.log10_sigma_z}
        batches[bid] = pred
        truth_props[bid] = {**{k: v * (1 + r.gauss(0, 0.03)) if k != "log10_sigma" else v + r.gauss(0, 0.08)
                               for k, v in pred.items()},
                            "strength_mpa": perf.Ex_gpa * 1000 * strain * (1 + r.gauss(0, 0.05)),
                            "ilss_mpa": 58 + r.gauss(0, 3)}

    rates = d_cfg["fault_rates"]
    n_records = d_cfg["records_per_seed"]
    per_day = math.ceil(n_records / DAYS)
    machines = [m for ms in TESTS.values() for m in ms]
    cal_machine = machines[int(r.random() * len(machines))]
    expired_days = max(1, round(rates["expired_calibration"] * DAYS * len(machines)))
    calibration_due = {m: START + dt.timedelta(days=DAYS + 200) for m in machines}
    calibration_due[cal_machine] = START + dt.timedelta(days=DAYS - expired_days - 1)
    drift = d_cfg["drift"]
    drift_days = {i for i in range(DAYS) if rng(seed, "drift-day", i).random() < drift["day_fraction"]}

    records: list[dict[str, Any]] = []
    faults: dict[str, str | None] = {}
    counter = {bid: 0 for bid in batches}
    history: dict[str, list[dict[str, Any]]] = {t: [] for t in TESTS}
    rid = 0
    for day in range(DAYS):
        date = (START + dt.timedelta(days=day)).isoformat()
        biased = drift["machine"] if day in drift_days else None
        for test, ms in TESTS.items():  # one reference coupon per machine per day
            f = contracts["tests"][test]["reference"]
            for m in ms:
                v = f["certified"] + r.gauss(0, f["sd"] * 0.7)
                if m == biased:
                    v = v * (1 + drift["bias"]) if test != "conductivity" else v + math.log10(1 + drift["bias"])
                rid += 1
                records.append(_record(rid, f"REF-{m}-{date}", "REF", test, m, date, {f["field"]: v}, contracts))
        for _ in range(per_day):
            test = list(TESTS)[int(r.random() * len(TESTS))]
            m = TESTS[test][int(r.random() * len(TESTS[test]))]
            bid = list(batches)[int(r.random() * len(batches))]
            counter[bid] += 1
            sid = f"PC26-{bid}-S{counter[bid]:03d}"
            props = truth_props[bid]
            vals = {k: _measure(k, props[k], r) for k in contracts["tests"][test]["fields"]}
            fault: str | None = None
            if m == biased:
                vals = {k: (v * (1 + drift["bias"]) if k != "log10_sigma" else v + math.log10(1 + drift["bias"]))
                        for k, v in vals.items()}
                fault = "drift"
            rec = _record(rid + 1, sid, bid, test, m, date, vals, contracts)
            rid += 1
            if dt.date.fromisoformat(date) > calibration_due[m]:
                fault = "expired_calibration"
            fault = fault or _inject(rec, test, history, rates, r)
            history[test].append(rec)
            records.append(rec)
            faults[rec["record_id"]] = fault
    return records, Registry(batches, calibration_due), faults


def _measure(k: str, v: float, r: random.Random) -> float:
    return v + r.gauss(0, 0.05) if k == "log10_sigma" else v * (1 + r.gauss(0, 0.02))


def _record(i, sid, bid, test, machine, date, vals, contracts) -> dict[str, Any]:
    return {"record_id": f"R{i:05d}", "specimen_id": sid, "batch_id": bid, "test_type": test,
            "standard": contracts["tests"][test]["standards"][0], "machine_id": machine, "test_date": date,
            "operator": "op-" + str(1 + i % 4), "values": {k: round(v, 4) for k, v in vals.items()}}


def _inject(rec: dict[str, Any], test: str, history, rates: dict[str, float], r: random.Random) -> str | None:
    roll = r.random()
    acc = 0.0
    for fault, rate in rates.items():
        if fault == "expired_calibration":
            continue
        acc += rate
        if roll < acc:
            break
    else:
        return None
    v = rec["values"]
    if fault == "unit_slip" and test == "tensile_0":
        v["modulus_gpa"] = round(v["modulus_gpa"] * 1000, 4)
    elif fault == "swapped_columns" and test == "tensile_0":
        v["modulus_gpa"], v["strength_mpa"] = v["strength_mpa"], v["modulus_gpa"]
    elif fault == "unknown_batch":
        rec["batch_id"] = "B9" + rec["batch_id"][2:]
        rec["specimen_id"] = rec["specimen_id"].replace("-B0", "-B9")
    elif fault == "duplicate_id" and history[test]:
        rec["specimen_id"] = history[test][int(r.random() * len(history[test]))]["specimen_id"]
        rec["batch_id"] = rec["specimen_id"].split("-")[1]
    elif fault == "extra_digit":
        k = next(iter(v))
        v[k] = round(v[k] * 10, 4) if k != "log10_sigma" else round(v[k] + 1.0, 4)
    elif fault == "wrong_standard":
        rec["standard"] = rec["standard"].rsplit("-", 1)[0] + "-08" if "ASTM" in rec["standard"] else "LAB-EL-07 rev 1"
    else:
        return None  # this fault does not apply to this test type
    return fault

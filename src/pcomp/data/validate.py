"""Validating lab test records before they reach analysis or model training.

Three layers, each reported separately so their value can be measured:
  schema    fields present and numeric (what a plain import does)
  ranges    physical bounds per field
  platform  contracts: standard version, machine, calibration at test date, batch lineage,
            duplicate specimens, field ratios (swapped columns), machine-day control charts on
            reference coupons; plus a model cross-check that flags but never rejects."""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from typing import Any

from pcomp import config


@dataclass
class Verdict:
    record_id: str
    status: str  # accepted | quarantined
    reasons: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)  # accepted, but a person should look


@dataclass
class Registry:
    """What the lab knows independently of the records: batches and their predicted properties,
    machine calibration dates."""

    batches: dict[str, dict[str, float]]  # batch id -> predicted value per field
    calibration_due: dict[str, dt.date]


def _num(x: Any) -> bool:
    return isinstance(x, int | float) and not isinstance(x, bool)


def validate(records: list[dict[str, Any]], registry: Registry, level: str = "platform",
             contracts: dict[str, Any] | None = None) -> list[Verdict]:
    c = contracts or config.load("contracts/tests")
    id_re = re.compile(c["specimen_id"])
    ref = c["reference_prefix"]
    out: list[Verdict] = []

    # machine-day control chart from reference coupons (platform only)
    bad_days: set[tuple[str, str]] = set()
    if level == "platform":
        for r in records:
            if str(r.get("specimen_id", "")).startswith(ref):
                t = c["tests"].get(r.get("test_type"))
                if not t:
                    continue
                f = t["reference"]
                v = r.get("values", {}).get(f["field"])
                if _num(v) and abs(v - f["certified"]) > c["control_chart_sigmas"] * f["sd"]:
                    bad_days.add((r.get("machine_id"), r.get("test_date")))

    seen: dict[tuple[str, str], str] = {}
    for r in records:
        rid = r.get("record_id", "?")
        if str(r.get("specimen_id", "")).startswith(ref):
            continue  # reference coupons check the machine; they are not results
        reasons: list[str] = []
        flags: list[str] = []
        t = c["tests"].get(r.get("test_type"))
        vals = r.get("values") or {}
        if t is None:
            reasons.append("unknown_test_type")
        else:
            missing = [k for k in t["fields"] if not _num(vals.get(k))]
            if missing:
                reasons.append("missing_field")
            if level in ("ranges", "platform") and not missing:
                for k, b in t["fields"].items():
                    if not b["min"] <= vals[k] <= b["max"]:
                        reasons.append(f"out_of_range:{k}")
            if level == "platform" and not missing:
                reasons += _contract_checks(r, t, c, id_re, registry, bad_days, seen)
                flags += _model_check(r, t, c, registry)
        status = "quarantined" if reasons else "accepted"
        out.append(Verdict(rid, status, reasons, flags if status == "accepted" else []))
    return out


def _contract_checks(r, t, c, id_re, registry: Registry, bad_days, seen) -> list[str]:
    reasons = []
    vals = r["values"]
    if r.get("standard") not in t["standards"]:
        reasons.append("wrong_standard")
    if r.get("machine_id") not in t["machines"]:
        reasons.append("wrong_machine")
    due = registry.calibration_due.get(r.get("machine_id"))
    test_date = dt.date.fromisoformat(r["test_date"]) if r.get("test_date") else None
    if due is None or test_date is None or test_date > due:
        reasons.append("calibration_expired")
    sid, batch = str(r.get("specimen_id", "")), r.get("batch_id")
    if not id_re.match(sid) or batch not in registry.batches or not sid.startswith(f"PC{sid[2:4]}-{batch}-"):
        reasons.append("lineage")
    key = (sid, r.get("test_type"))
    if key in seen:
        reasons.append("duplicate_specimen")
    else:
        seen[key] = r["record_id"]
    if "ratio" in t:
        q = vals[t["ratio"]["numerator"]] / vals[t["ratio"]["denominator"]]
        if not t["ratio"]["min"] <= q <= t["ratio"]["max"]:
            reasons.append("implausible_ratio")
    if (r.get("machine_id"), r.get("test_date")) in bad_days:
        reasons.append("control_chart")
    return reasons


def _model_check(r, t, c, registry: Registry) -> list[str]:
    pred = registry.batches.get(r.get("batch_id"), {})
    flags = []
    for k in t["fields"]:
        if k not in pred:
            continue
        p, v = pred[k], r["values"][k]
        sd = abs(p) * c["model_relative_sd"][k] if k != "log10_sigma" else c["model_relative_sd"][k]
        if sd > 0 and abs(v - p) > c["model_check_sigmas"] * sd:
            flags.append(f"far_from_model:{k}")
    return flags

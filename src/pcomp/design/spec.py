"""Requirement sets: a panel, bounds on performance, and what to minimise."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from pcomp.config import config_dir
from pcomp.physics.design import Panel


@dataclass(frozen=True)
class Spec:
    name: str
    note: str
    panel: Panel
    require: dict[str, tuple[float | None, float | None]]
    minimise: str

    @classmethod
    def from_dict(cls, name: str, d: dict[str, Any]) -> Spec:
        req = {k: (v.get("min"), v.get("max")) for k, v in d["require"].items()}
        return cls(name, d.get("note", ""), Panel(**d["panel"]), req, d.get("minimise", "areal_mass"))

    def violations(self, perf: dict[str, float]) -> dict[str, float]:
        """Relative amount by which each requirement is missed (empty when all are met)."""
        out = {}
        for k, (lo, hi) in self.require.items():
            v = perf[k]
            scale = max(abs(lo or 0.0), abs(hi or 0.0), 1.0)
            if lo is not None and v < lo:
                out[k] = (lo - v) / scale
            if hi is not None and v > hi:
                out[k] = (v - hi) / scale
        return out

    def feasible(self, perf: dict[str, float]) -> bool:
        return not self.violations(perf)


def load_specs(name: str = "dev", root: Path | None = None) -> list[Spec]:
    path = (root or config_dir()) / "specs" / f"{name}.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [Spec.from_dict(k, v) for k, v in raw["specs"].items()]

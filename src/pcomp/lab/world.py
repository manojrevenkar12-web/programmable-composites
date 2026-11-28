from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml

from pcomp.config import config_dir


def load_world(name: str) -> dict[str, Any]:
    raw = yaml.safe_load((config_dir() / "lab" / f"{name}.yaml").read_text(encoding="utf-8"))
    parent = raw.pop("inherits", None)
    return _merge(load_world(parent), raw) if parent else raw


def _merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def world_files() -> list[Path]:
    return sorted((config_dir() / "lab").glob("*.yaml"))

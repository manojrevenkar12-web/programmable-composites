"""Settings come from config/*.yaml. config/lab/ holds the simulated world's hidden truth and is
read only by pcomp.lab."""

from __future__ import annotations

import os
from functools import cache
from pathlib import Path
from typing import Any

import yaml


def config_dir() -> Path:
    env = os.environ.get("PCOMP_CONFIG_DIR")
    return Path(env) if env else Path(__file__).resolve().parents[2] / "config"


@cache
def load(name: str) -> dict[str, Any]:
    if name.replace("\\", "/").startswith("lab/"):
        raise PermissionError("config/lab is read only by pcomp.lab (AGENTS.md, invariant 2)")
    with (config_dir() / f"{name}.yaml").open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)

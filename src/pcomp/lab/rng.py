"""Keyed random numbers: the same key gives the same draw in every strategy (common random numbers)."""

from __future__ import annotations

import hashlib
import random


def rng(*key: object) -> random.Random:
    return random.Random(int.from_bytes(hashlib.sha256("|".join(map(str, key)).encode()).digest()[:8], "big"))

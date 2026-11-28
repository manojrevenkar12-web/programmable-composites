"""pcomp lab dev | heldout | verify-heldout | check | smoke | export-demo"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import multiprocessing as mp
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from typing import Any

from pcomp.lab import report as R
from pcomp.lab.evaluate import aggregate, run_seed
from pcomp.lab.world import load_world

REPORTS = R.ROOT / "reports"
LOCK = REPORTS / "heldout.lock"
SPECS = {"world": "dev", "heldout": "heldout"}


def _one(args: tuple[str, int]) -> dict[str, Any]:
    name, seed = args
    import torch

    torch.set_num_threads(1)
    return run_seed(load_world(name), seed, SPECS[name])


def run_world(name: str, seeds: list[int] | None = None, workers: int = 2) -> dict[str, Any]:
    w = load_world(name)
    todo = [(name, s) for s in (seeds or w["seeds"])]
    with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("spawn")) as pool:
        runs = list(pool.map(_one, todo))
    out = aggregate(runs)
    out["world"] = w["name"]
    out["per_seed"] = {str(r["seed"]): {"design": r["design"], "campaign": r["campaign"], "seconds": r["seconds"]}
                       for r in runs}
    return out


def _load(path) -> dict[str, Any] | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def generated(dev: dict[str, Any]) -> dict[str, str]:
    heldout = _load(REPORTS / "heldout.json")
    lock = LOCK.read_text(encoding="utf-8") if LOCK.exists() else None
    return {
        "reports/RESULTS.md": R.results_md(dev, heldout, lock),
        "docs/charts/inverse-design.svg": R.design_chart(dev),
        "docs/charts/formulation-campaign.svg": R.campaign_chart(dev),
        "README.md#lab": R.block(dev, heldout),
    }


def write_generated(dev: dict[str, Any]) -> None:
    for path, text in generated(dev).items():
        if path == "README.md#lab":
            R.write_readme(text)
        else:
            (R.ROOT / path).parent.mkdir(parents=True, exist_ok=True)
            (R.ROOT / path).write_text(text, encoding="utf-8")


def check() -> int:
    """Generated files match what reports/dev.json produces, and the held-out lock holds."""
    dev = _load(REPORTS / "dev.json")
    if dev is None:
        print("no reports/dev.json; run `pcomp lab dev`")
        return 1
    stale = []
    for path, text in generated(dev).items():
        current = R.readme_block_current() if path == "README.md#lab" else \
            ((R.ROOT / path).read_text(encoding="utf-8") if (R.ROOT / path).exists() else None)
        if current != text:
            stale.append(path)
    if stale:
        print("stale generated files (run `pcomp lab report`):", ", ".join(stale))
        return 1
    print("generated files match reports/dev.json")
    return verify_heldout()


def verify_heldout() -> int:
    if not LOCK.exists():
        print("no held-out lock yet")
        return 0
    want = LOCK.read_text(encoding="utf-8").split()[1]
    got = R.sha256((REPORTS / "heldout.json").read_text(encoding="utf-8"))
    if want != got:
        print(f"reports/heldout.json does not match its lock ({got[:12]} != {want[:12]})")
        return 1
    print("held-out results match their lock")
    return 0


def smoke() -> int:
    """One dev seed, two requirement sets: the claims the README makes must hold on this machine."""
    import torch

    torch.set_num_threads(1)
    r = run_seed(load_world("world"), 1, "dev")
    a = aggregate([r])
    d, c, q = a["design"], a["campaign"], a["data"]
    checks = {
        "platform never hands over an unverified design": d["platform"]["false_claim_pct"] == 0,
        "platform meets at least as many requests as simulator-only search":
            d["platform"]["success_pct"] >= d["simulator-ga"]["success_pct"],
        "ensemble buckling error under 5%": a["surrogates"]["deep-ensemble"]["buckling_error_pct"] < 5,
        "assistant never proves a formulation that truly fails": c["assistant"]["false_declaration_pct"] == 0,
        "contract pipeline catches more than ranges alone": q["platform"]["recall_pct"] > q["ranges"]["recall_pct"],
    }
    for k, ok in checks.items():
        print(("ok   " if ok else "FAIL ") + k)
    return 0 if all(checks.values()) else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="pcomp lab")
    ap.add_argument("mode", choices=["dev", "report", "heldout", "verify-heldout", "check", "smoke", "demo"])
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args(argv)
    if args.mode == "dev":
        dev = run_world("world", workers=args.workers)
        (REPORTS / "dev.json").write_text(R.dump(dev), encoding="utf-8")
        write_generated(dev)
        print(R.design_table(dev))
        return 0
    if args.mode == "report":
        write_generated(_load(REPORTS / "dev.json"))
        return 0
    if args.mode == "heldout":
        if LOCK.exists():
            print("held-out seeds were already run; results are locked in reports/heldout.lock")
            return 1
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=R.ROOT).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "src", "config"], capture_output=True, text=True,
                               cwd=R.ROOT).stdout.strip()
        if not commit or dirty:
            print("commit src/ and config/ first: the lock records the commit the held-out run used")
            return 1
        out = run_world("heldout", workers=args.workers)
        text = R.dump(out)
        (REPORTS / "heldout.json").write_text(text, encoding="utf-8")
        LOCK.write_text(f"sha256 {R.sha256(text)}\ncommit {commit}\nrun {dt.date.today().isoformat()}\n",
                        encoding="utf-8")
        write_generated(_load(REPORTS / "dev.json"))
        print(R.design_table(out))
        return 0
    if args.mode == "demo":
        from pcomp.lab.demo import main as demo_main

        return demo_main()
    if args.mode == "verify-heldout":
        return verify_heldout()
    if args.mode == "check":
        return check()
    return smoke()


if __name__ == "__main__":
    sys.exit(main())

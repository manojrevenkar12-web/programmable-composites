"""Command line: `pcomp lab ...` runs the simulated world; `pcomp serve` starts the API."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print("usage: pcomp lab {dev,report,heldout,verify-heldout,check,smoke,demo}\n       pcomp serve [--port 8000]")
        return 0
    if args[0] == "lab":
        from pcomp.lab.cli import main as lab_main

        return lab_main(args[1:])
    if args[0] == "serve":
        import uvicorn

        port = int(args[args.index("--port") + 1]) if "--port" in args else 8000
        uvicorn.run("pcomp.api.app:app", host="0.0.0.0", port=port)
        return 0
    print(f"unknown command {args[0]!r}")
    return 2


if __name__ == "__main__":
    sys.exit(main())

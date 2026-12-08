"""uo: the study and the service.

uo dev        every design on the dev worlds; writes results/dev.json and prints its hash
uo heldout    the one held-out run (refuses a second time)
uo claims     the pre-registered claims against the latest results
uo readme     regenerate README.md and docs/charts from results/
uo serve      run the Oracle service (FastAPI)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="uo")
    ap.add_argument("command", choices=["dev", "heldout", "claims", "readme", "serve", "data", "train"])
    ap.add_argument("--root", default=".")
    ap.add_argument("--port", type=int, default=8080)
    a = ap.parse_args(argv)
    root = Path(a.root)
    if a.command == "dev":
        from uo.lab import study

        print("dev hash", study.write(root, "dev", study.study(root, "dev")))
    elif a.command == "heldout":
        from uo.lab import claims

        try:
            rec = claims.run_heldout(root)
        except claims.HeldoutLocked as e:
            print(e, file=sys.stderr)
            return 2
        print(f"held-out: {rec['held']} of {len(rec['claims'])} claims held (hash {rec['hash']})")
    elif a.command == "claims":
        from uo.lab import claims

        print(json.dumps(claims.latest(root), indent=1))
    elif a.command == "readme":
        from uo.lab import report

        report.write(root)
    elif a.command == "data":
        from uo.lab import lineage

        print(lineage.write_data(root))
    elif a.command == "train":
        from uo.lab import lineage

        rec = lineage.train(root)
        print(json.dumps({k: v for k, v in rec.items() if k.startswith("auc_")}, indent=1))
    elif a.command == "serve":
        import uvicorn

        from uo.service.app import create_app

        uvicorn.run(create_app(root), host="0.0.0.0", port=a.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

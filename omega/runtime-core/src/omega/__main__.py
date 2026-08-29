from __future__ import annotations
import argparse, json
from .runtime import HERMESOmegaRuntime

def main() -> int:
    parser=argparse.ArgumentParser(description="HERMES Omega Runtime Core")
    parser.add_argument("--db",required=True,help="SQLite path")
    parser.add_argument("--boot",action="store_true")
    args=parser.parse_args()
    runtime=HERMESOmegaRuntime(args.db)
    if args.boot: runtime.boot()
    print(json.dumps({"status":runtime.state.status.value,"health":runtime.health.health(),"architecture_version":runtime.state.architecture_version},ensure_ascii=False))
    return 0

if __name__=="__main__": raise SystemExit(main())

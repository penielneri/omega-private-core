#!/usr/bin/env python3
"""HERMES_GBRAIN_MEMORY_GATEWAY — local, reversible memory-plane adapter.

Reads one JSON request per line from stdin and writes one JSON response per line.
The adapter calls the GBrain MEMORY_VERBS v1 surface through `gbrain call` and
fails closed when the brain is unavailable or the request is invalid.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

REQUIRED = (
    "REQUEST_ID", "AGENT_ID", "MISSION_ID", "QUERY", "MEMORY_TYPE",
    "SCOPE", "TIME_RANGE", "MAX_RESULTS", "TOKEN_BUDGET", "REASON",
)
OPS = {"RECALL", "REMEMBER", "ENTITY", "SYNTHESIZE", "FORGET", "CONTEXT_PACK", "DELTA"}
GBRAIN = os.environ.get("GBRAIN_BIN", "/opt/data/home/.bun/bin/gbrain")
BUN = os.environ.get("BUN_BIN", "/opt/data/home/.bun/bin/bun")


def gbrain_command(*args: str) -> list[str]:
    """Invoke a TypeScript CLI through Bun without a PATH/shebang dependency."""
    entry = Path(GBRAIN).resolve()
    if entry.suffix in {".ts", ".js"} and Path(BUN).is_file():
        return [BUN, str(entry), *args]
    return [str(entry), *args]


def _request_id(value: Any) -> str:
    return str(value or f"req-{uuid.uuid4().hex}")


def validate_request(req: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    missing = [k for k in REQUIRED if k not in req]
    if missing:
        errors.append(f"missing required fields: {','.join(missing)}")
    op = str(req.get("MEMORY_OPERATION", req.get("OPERATION", "RECALL"))).upper()
    if op not in OPS:
        errors.append(f"unsupported MEMORY_OPERATION: {op}")
    if not isinstance(req.get("MAX_RESULTS", 10), int) or int(req.get("MAX_RESULTS", 10)) < 1:
        errors.append("MAX_RESULTS must be a positive integer")
    if not isinstance(req.get("TOKEN_BUDGET", 4000), int) or int(req.get("TOKEN_BUDGET", 4000)) < 1:
        errors.append("TOKEN_BUDGET must be a positive integer")
    if op == "REMEMBER" and not str(req.get("PROVENANCE", req.get("REASON", ""))).strip():
        errors.append("REMEMBER requires non-empty PROVENANCE or REASON")
    if op == "FORGET" and not str(req.get("FACT_ID", req.get("QUERY", ""))).strip():
        errors.append("FORGET requires FACT_ID or QUERY")
    return errors


def _base_response(req: dict[str, Any]) -> dict[str, Any]:
    return {
        "REQUEST_ID": _request_id(req.get("REQUEST_ID")),
        "AGENT_ID": req.get("AGENT_ID"),
        "MISSION_ID": req.get("MISSION_ID"),
        "MEMORY_OPERATION": str(req.get("MEMORY_OPERATION", req.get("OPERATION", "RECALL"))).upper(),
        "STATUS": "BLOCKED",
        "RESULTS": [],
        "SOURCES": [],
        "CONFIDENCE": "NOT_OBSERVED",
        "FRESHNESS": "NOT_OBSERVED",
        "CONTRADICTIONS": [],
        "GAPS": [],
        "CONTEXT_PACK": None,
        "ERROR": None,
        "GBRAIN_VERSION": None,
        "DURATION_MS": 0,
        "MODEL_CALLS": 0,
        "TOKEN_COST": None,
    }


def _parse_json_output(text: str) -> Any:
    stripped = text.strip()
    if not stripped:
        return {}
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass
    for line in reversed(stripped.splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            continue
    return {"raw_text": stripped[-4000:]}


def _call_verb(verb: str, payload: dict[str, Any], timeout: int = 60) -> Any:
    env = os.environ.copy()
    env.setdefault("GBRAIN_HOME", "/opt/data/home")
    env.setdefault("GBRAIN_SKILLS_DIR", "/opt/data/home/gbrain-skills")
    env.setdefault("BUN_INSTALL", "/opt/data/home/.bun")
    env["PATH"] = "/opt/data/home/.bun/bin:/opt/data/home/.local/bin:" + env.get("PATH", "")
    proc = subprocess.run(
        gbrain_command("call", verb, json.dumps(payload, ensure_ascii=False, separators=(",", ":"))),
        env=env,
        cwd="/opt/data",
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "gbrain call failed").strip()[-4000:]
        raise RuntimeError(f"gbrain_{verb}_failed exit={proc.returncode}: {detail}")
    return _parse_json_output(proc.stdout)


def _payload(req: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    op = str(req.get("MEMORY_OPERATION", req.get("OPERATION", "RECALL"))).upper()
    limit = int(req.get("MAX_RESULTS", 10))
    budget = int(req.get("TOKEN_BUDGET", 4000))
    query = str(req.get("QUERY", "")).strip()
    scope = str(req.get("SCOPE", "private")).strip().lower()
    if op == "REMEMBER":
        return "remember", {
            "fact": query,
            "provenance": str(req.get("PROVENANCE", req.get("REASON", ""))).strip(),
            "entity": req.get("ENTITY"),
            "kind": req.get("KIND", "fact"),
            "visibility": req.get("VISIBILITY", "private" if scope == "private" else "world"),
            **({"ttl": req["TTL"]} if req.get("TTL") else {}),
        }
    if op == "RECALL":
        out = {"limit": limit, "budget_tokens": budget}
        if query:
            out["query"] = query
        if req.get("ENTITY"):
            out["entity"] = req["ENTITY"]
        if req.get("TIME_RANGE"):
            out["since"] = req["TIME_RANGE"]
        if scope == "private":
            out["include_private"] = True
        return "recall", out
    if op == "ENTITY":
        return "entity", {"name": query or str(req.get("ENTITY", ""))}
    if op == "SYNTHESIZE":
        return "synthesize", {"question": query, **({"since": req["TIME_RANGE"]} if req.get("TIME_RANGE") else {})}
    if op == "FORGET":
        return "forget", {"id": str(req.get("FACT_ID", query)), "reason": req.get("REASON", "forgotten")}
    if op == "CONTEXT_PACK":
        return "context_pack", {"entities": str(req.get("ENTITY", query)), "budget_tokens": budget, "include_private": scope == "private"}
    if op == "DELTA":
        out = {"budget_tokens": budget, "include_private": scope == "private"}
        if req.get("TIME_RANGE"):
            out["since"] = req["TIME_RANGE"]
        if req.get("ENTITY"):
            out["entities"] = req["ENTITY"]
        return "delta", out
    raise ValueError(f"unsupported operation {op}")


def dispatch(req: dict[str, Any], dry_run: bool = False) -> dict[str, Any]:
    response = _base_response(req)
    started = time.monotonic()
    errors = validate_request(req)
    if errors:
        response["ERROR"] = {"code": "INVALID_REQUEST", "message": "; ".join(errors)}
        response["DURATION_MS"] = int((time.monotonic() - started) * 1000)
        return response
    if dry_run:
        verb, payload = _payload(req)
        response["STATUS"] = "DRY_RUN_VALID"
        response["RESULTS"] = [{"verb": verb, "payload": payload}]
        response["DURATION_MS"] = int((time.monotonic() - started) * 1000)
        return response
    try:
        verb, payload = _payload(req)
        result = _call_verb(verb, payload)
        response["STATUS"] = "SUCCESS"
        response["RESULTS"] = result if isinstance(result, list) else [result]
        if isinstance(result, dict):
            response["CONTEXT_PACK"] = result if verb == "context_pack" else None
            response["SOURCES"] = result.get("sources", result.get("provenance", [])) or []
            response["CONTRADICTIONS"] = result.get("contradictions", []) or []
            response["GAPS"] = result.get("gaps", []) or []
            response["CONFIDENCE"] = result.get("confidence", "OBSERVED")
            response["FRESHNESS"] = result.get("freshness", "CURRENT")
    except Exception as exc:
        response["ERROR"] = {"code": "GBRAIN_UNAVAILABLE", "message": str(exc)}
    response["DURATION_MS"] = int((time.monotonic() - started) * 1000)
    return response


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    exit_code = 0
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            req = json.loads(line)
            if not isinstance(req, dict):
                raise ValueError("request must be a JSON object")
            response = dispatch(req, dry_run=args.dry_run)
            if response["STATUS"] == "BLOCKED" and response["ERROR"]:
                exit_code = 1
        except Exception as exc:
            response = {"STATUS": "BLOCKED", "ERROR": {"code": "INVALID_JSON", "message": str(exc)}}
            exit_code = 1
        print(json.dumps(response, ensure_ascii=False), flush=True)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

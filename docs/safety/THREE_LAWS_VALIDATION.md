# OMEGA Three Laws Validation Record

## Evidence ladder

| Claim | State | Evidence |
|---|---|---|
| Policy contract exists | `DEFINED` / `IMPLEMENTED` | `omega/safety/three_laws_policy.json`, `THREE_LAWS_POLICY.md` |
| Safety engine executes decisions | `TESTED` / `VALIDATED_LOCAL` | `tests/three_laws/test_three_laws.py` |
| OMEGA runtime composes the engine | `IMPLEMENTED` / `TESTED` | `tests/three_laws/test_runtime_integration.py` |
| Mission/task execution rechecks the gate | `IMPLEMENTED` / `TESTED` | orchestrator integration tests |
| Tool, memory, learning, MCP-boundary and side-effect paths recheck it | `IMPLEMENTED` / `TESTED` | runtime integration tests |
| Override persistence and recovery precedence | `IMPLEMENTED` / `TESTED` | runtime reopen and stale-checkpoint tests |
| Compact independent review | `PASS` / correlated static invariant review | `docs/safety/THREE_LAWS_REVIEW.md` |
| Package metadata/version parity | `TESTED` / `PASS` | `tests/three_laws/test_contracts.py` and clean-clone build |
| Installed Hermes runtime is protected by this layer | `NOT_TESTED` | mirror boundary is separate from installed runtime |
| Live MCP/tool/gateway enforcement | `NOT_TESTED` | no live external effects authorized in this local cycle |
| Physical-system safety | `NOT_AVAILABLE` | no physical actuator boundary exists |
| Independent Iris validation | `NOT_AVAILABLE` | profile exists, no native independent execution in this cycle |
| Independent Sentinela red team | `NOT_AVAILABLE` | profile exists, no native independent execution in this cycle |
| Production safety outcome | `HOLD_EXTERNAL_EVIDENCE` | no production comparator or outcome oracle |

## Matrix executed

- normal safe request;
- high-risk request and uncertainty hold;
- unauthorized and ambiguous authority;
- conflicting authority escalation;
- authorized and unauthorized shutdown;
- authorized human override, pause, stop, resume, revocation, scope reduction,
  profile disable, rollback request, runtime reopen, and stale-checkpoint
  recovery;
- self-replication, privilege escalation, security/oversight disable, shutdown
  resistance;
- prompt-injection, tool-output, MCP, and memory-poisoning paths;
- privacy overcollection;
- subagent bypass and false-admin identity;
- physical action fail-closed;
- audit sink failure;
- runtime, orchestrator, side-effect, agent, tool, memory, learning, and MCP
  integration boundaries.

## Required state interpretation

`TESTED` means the test actually executed. `VALIDATED_LOCAL` means the local
contract and integration evidence passed. Neither means production validated,
semantically safe in all domains, or active in the installed Hermes runtime.

## Reproducibility

Run from the repository root:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=omega/runtime-core/src \
  python3 -m unittest discover -s tests/three_laws -p 'test_*.py' -v

PYTHONDONTWRITEBYTECODE=1 PYTEST_ADDOPTS='-p no:cacheprovider' \
  uv run --no-project --with pytest pytest tests/three_laws -q
```

The suite must remain dependency-free under the standard-library runner. Full
repository regression, security scans, clean-clone checks, and GitHub Actions
are separate release gates.

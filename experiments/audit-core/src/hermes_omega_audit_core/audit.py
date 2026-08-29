"""Evidence-backed architecture inventory runner."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from .classification import derive_status
from .registries import (
    CapabilityRegistry,
    EvidenceRecord,
    EvidenceRegistry,
    ModuleRecord,
)
from .store import AuditStore


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()


def artifact_sha256(path: str | Path) -> str:
    target = Path(path)
    if not target.exists() or target.is_symlink():
        raise ValueError(f"unsafe or missing artifact: {target}")
    digest = hashlib.sha256()
    if target.is_file():
        digest.update(target.read_bytes())
        return digest.hexdigest()
    entries = sorted(target.rglob("*"))
    symlinks = [item for item in entries if item.is_symlink()]
    if symlinks:
        raise ValueError(
            "symlinks are not allowed in artifact directories: "
            + ", ".join(item.relative_to(target).as_posix() for item in symlinks)
        )
    files = [
        item
        for item in entries
        if item.is_file()
        and "__pycache__" not in item.parts
        and item.suffix != ".pyc"
    ]
    for item in files:
        relative = item.relative_to(target).as_posix().encode()
        digest.update(relative)
        digest.update(b"\0")
        digest.update(item.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


class AuditRunner:
    def __init__(self, store: AuditStore) -> None:
        self.store = store
        self.capabilities = CapabilityRegistry(store)
        self.evidence = EvidenceRegistry(store)

    def inventory(
        self,
        catalog: Mapping[str, Any],
        *,
        run_id: str,
        test_receipts: Mapping[str, Sequence[Mapping[str, Any]]],
    ) -> list[ModuleRecord]:
        modules = catalog.get("modules")
        if not isinstance(modules, list) or not modules:
            raise ValueError("catalog modules must be a non-empty list")
        records: list[ModuleRecord] = []
        seen: set[str] = set()
        for item in modules:
            module_id = item.get("module_id")
            if not isinstance(module_id, str) or not module_id or module_id in seen:
                raise ValueError("module IDs must be unique non-empty strings")
            seen.add(module_id)
            evidence_records: list[EvidenceRecord] = []
            implementation_evidence: list[dict[str, Any]] = []
            blockers: list[str] = []
            for kind, paths in (
                ("implementation", item.get("implementation_files", [])),
                ("test_evidence", item.get("test_evidence", [])),
            ):
                if not isinstance(paths, list):
                    raise TypeError(f"{kind} paths must be a list")
                for raw_path in paths:
                    try:
                        digest = artifact_sha256(raw_path)
                    except ValueError as exc:
                        blockers.append(str(exc))
                        continue
                    evidence_id = hashlib.sha256(
                        _canonical([run_id, module_id, kind, raw_path, digest])
                    ).hexdigest()
                    evidence_records.append(
                        EvidenceRecord(
                            evidence_id=evidence_id,
                            module_id=module_id,
                            kind=kind,
                            path=str(Path(raw_path)),
                            sha256=digest,
                            execution_state="OBSERVED",
                            run_id=run_id,
                        )
                    )
                    if kind == "implementation":
                        implementation_evidence.append(
                            {"path": str(raw_path), "digest_verified": True}
                        )
            supplied_tests = [dict(receipt) for receipt in test_receipts.get(module_id, ())]
            for receipt in supplied_tests:
                receipt_digest = hashlib.sha256(_canonical(receipt)).hexdigest()
                evidence_records.append(
                    EvidenceRecord(
                        evidence_id=hashlib.sha256(
                            _canonical(
                                [run_id, module_id, "execution_receipt", receipt_digest]
                            )
                        ).hexdigest(),
                        module_id=module_id,
                        kind="execution_receipt",
                        path=f"urn:receipt:{receipt_digest}",
                        sha256=receipt_digest,
                        execution_state=str(receipt.get("state", "INVALID")),
                        run_id=run_id,
                        payload=receipt,
                    )
                )
            decision = derive_status(
                {
                    "declared": True,
                    "implementation_artifacts": implementation_evidence,
                    "executed_tests": supplied_tests,
                    "simulation_artifacts": [],
                    "blocked_reasons": blockers,
                }
            )
            row_payload = {
                "module_id": module_id,
                "name": item.get("name"),
                "version": item.get("version"),
                "status": decision.status,
                "integration_scope": item.get("integration"),
                "reason": decision.reason,
                "run_id": run_id,
                "evidence_ids": sorted(record.evidence_id for record in evidence_records),
            }
            if not all(
                isinstance(row_payload[field], str) and row_payload[field]
                for field in ("name", "version", "integration_scope")
            ):
                raise ValueError(f"incomplete module metadata: {module_id}")
            record = ModuleRecord(
                module_id=module_id,
                name=row_payload["name"],
                version=row_payload["version"],
                status=decision.status,
                integration_scope=row_payload["integration_scope"],
                reason=decision.reason,
                run_id=run_id,
                row_digest=hashlib.sha256(_canonical(row_payload)).hexdigest(),
            )
            self.capabilities.upsert(record)
            for evidence_record in evidence_records:
                self.evidence.add(evidence_record)
            records.append(record)
        return records

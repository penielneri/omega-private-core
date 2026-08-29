from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))


def test_secret_scan_redacts_confirmed_secret(tmp_path: Path) -> None:
    from secret_scan import scan_tree

    (tmp_path / "config.txt").write_text("OPENAI_API_KEY=" + "sk-" + "abc123456789012345678901234567890\n", encoding="utf-8")
    report = scan_tree(tmp_path)

    assert report["status"] == "BLOCKED"
    assert report["findings"][0]["finding"] == "CONFIRMED_SECRET"
    assert "abc123" not in json.dumps(report)


def test_pii_scan_redacts_personal_email(tmp_path: Path) -> None:
    from pii_scan import scan_tree

    (tmp_path / "notes.md").write_text("Contact private.person@" + "private.invalid for details.\n", encoding="utf-8")
    report = scan_tree(tmp_path)

    assert report["status"] == "BLOCKED"
    assert report["findings"][0]["finding"] == "PERSONAL_EMAIL"
    assert "private.person@example.com" not in json.dumps(report)


def test_evolution_detector_ignores_runtime_noise() -> None:
    from evolution_detector import classify_path

    assert classify_path("src/omega/runtime.py") == "REPOSITORY_RELEVANT"
    assert classify_path("artifacts/runtime.sqlite3") == "EXCLUDE_RUNTIME_DATA"
    assert classify_path("logs/session.log") == "EXCLUDE_RUNTIME_DATA"


def test_publication_lock_is_fail_closed() -> None:
    from repo_policy import publication_allowed

    assert publication_allowed({"publication_lock": True, "private": True}) is True
    assert publication_allowed({"publication_lock": False, "private": True}) is False
    assert publication_allowed({"publication_lock": True, "private": False}) is False

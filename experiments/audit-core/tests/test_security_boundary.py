from __future__ import annotations

import ast
import unittest
from pathlib import Path


class SecurityBoundaryTests(unittest.TestCase):
    def test_candidate_has_no_network_process_or_messaging_import_path(self) -> None:
        root = Path(__file__).resolve().parents[1] / "src/hermes_omega_audit_core"
        banned_roots = {
            "subprocess",
            "socket",
            "requests",
            "httpx",
            "urllib",
            "smtplib",
            "ftplib",
            "paramiko",
            "webbrowser",
        }
        findings: list[str] = []
        for source in sorted(root.glob("*.py")):
            tree = ast.parse(source.read_text(), filename=str(source))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [alias.name.split(".", 1)[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module.split(".", 1)[0]]
                else:
                    names = []
                for name in names:
                    if name in banned_roots:
                        findings.append(f"{source.name}:{name}")
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    if node.func.id in {"eval", "exec"}:
                        findings.append(f"{source.name}:{node.func.id}")
        self.assertEqual(findings, [])


if __name__ == "__main__":
    unittest.main()

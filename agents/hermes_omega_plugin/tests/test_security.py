from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path


PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT))


class OmegaPluginSecurityTests(unittest.TestCase):
    def test_plugin_security_surface_is_bounded(self) -> None:
        banned_imports = {
            "subprocess",
            "socket",
            "requests",
            "httpx",
            "smtplib",
            "ftplib",
            "paramiko",
        }
        findings: list[str] = []
        for source in sorted(PLUGIN_ROOT.glob("*.py")):
            tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    roots = [alias.name.split(".", 1)[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    roots = [node.module.split(".", 1)[0]]
                else:
                    roots = []
                for root in roots:
                    if root in banned_imports:
                        findings.append(f"{source.name}:import:{root}")
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    if node.func.id in {"eval", "exec"}:
                        findings.append(f"{source.name}:call:{node.func.id}")
            text = source.read_text(encoding="utf-8")
            for forbidden in ("context.llm", "register_tool(", "send_message", "tool_call("):
                if forbidden in text:
                    findings.append(f"{source.name}:text:{forbidden}")
        self.assertEqual(findings, [])

    def test_memory_gateway_rejects_non_loopback_before_network(self) -> None:
        from live_runtime import _openviking_memory_probe

        result = _openviking_memory_probe(
            "controlled query",
            endpoint="https://external.example.invalid/openviking",
        )
        self.assertEqual(result["status"], "BLOCKED_EXTERNAL")
        self.assertEqual(result["count"], 0)


if __name__ == "__main__":
    unittest.main()

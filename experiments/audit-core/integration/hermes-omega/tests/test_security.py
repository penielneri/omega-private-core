from __future__ import annotations

import ast
import unittest
from pathlib import Path


PLUGIN_ROOT = Path(__file__).resolve().parents[1]


class OmegaPluginSecurityTests(unittest.TestCase):
    def test_plugin_has_no_network_process_tool_or_llm_path(self) -> None:
        banned_imports = {
            "subprocess",
            "socket",
            "requests",
            "httpx",
            "urllib",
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


if __name__ == "__main__":
    unittest.main()

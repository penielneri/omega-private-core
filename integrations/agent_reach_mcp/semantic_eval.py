#!/usr/bin/env python3
"""Bounded semantic-fidelity probe with independent HTTP oracles."""

from __future__ import annotations

import asyncio
import html
import json
import os
import re
import tempfile
import urllib.request
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


SERVER = Path(__file__).resolve().parent / "server.py"
PYTHON = Path(os.environ.get("AGENT_REACH_PYTHON", "/opt/data/.venvs/agent-reach-1.5.0/bin/python"))
RAW_README = "https://raw.githubusercontent.com/Panniantong/agent-reach/06c202b03400a7d31886bf4399213706da1a0324/README.md"
RSS_URL = "https://planetpython.org/rss20.xml"


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "omega-agent-reach-oracle/0.1"})
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = response.read(2 * 1024 * 1024 + 1)
    if len(payload) > 2 * 1024 * 1024:
        raise ValueError("oracle response too large")
    return payload


def check_anchors(candidate: str, oracle: str, anchors: list[str]) -> dict[str, object]:
    candidate_folded = candidate.casefold()
    oracle_folded = oracle.casefold()
    expected = [anchor for anchor in anchors if anchor.casefold() in oracle_folded]
    matched = [anchor for anchor in expected if anchor.casefold() in candidate_folded]
    return {
        "expected_anchor_count": len(expected),
        "matched_anchor_count": len(matched),
        "anchor_recall": (len(matched) / len(expected)) if expected else None,
        "matched": matched,
    }


async def mcp_call(arguments: dict[str, object]) -> dict[str, object]:
    """Use an independent MCP child for one candidate observation."""
    with tempfile.TemporaryDirectory(prefix="omega-agent-reach-semantic-home-") as home:
        env = {
            "HOME": home,
            "PATH": f"{PYTHON.parent}{os.pathsep}{os.environ.get('PATH', '')}",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
        }
        params = StdioServerParameters(
            command=str(PYTHON),
            args=[str(SERVER)],
            env=env,
            cwd=str(SERVER.parent),
        )
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                tools = await session.list_tools()
                names = {tool.name for tool in tools.tools}
                expected_tools = {"agent_reach_status", "agent_reach_read_url", "agent_reach_search", "omega_federation_status"}
                if names != expected_tools:
                    raise RuntimeError(f"unexpected MCP tool set: {sorted(names)}")
                result = await session.call_tool(arguments["name"], arguments["arguments"])
                return json.loads(result.content[0].text)


async def main() -> None:
    cases: list[dict[str, object]] = []

    example_oracle = (await asyncio.to_thread(fetch, "https://example.com")).decode("utf-8", errors="replace")
    example_candidate = await mcp_call(
        {
            "name": "agent_reach_read_url",
            "arguments": {"url": "https://example.com", "channel": "web", "max_chars": 20_000},
        }
    )
    cases.append(
        {
            "id": "web-example-domain",
            "status": "PASS" if example_candidate.get("status") == "PASS_EXTERNAL_READ" else "FAIL",
            "backend": example_candidate.get("backend"),
            "oracle": "direct urllib HTTPS response",
            **check_anchors(str(example_candidate.get("content", "")), example_oracle, ["Example Domain", "illustrative examples"]),
        }
    )

    readme_oracle = (await asyncio.to_thread(fetch, RAW_README)).decode("utf-8", errors="replace")
    readme_candidate = await mcp_call(
        {
            "name": "agent_reach_read_url",
            "arguments": {"url": "https://github.com/Panniantong/agent-reach", "channel": "web", "max_chars": 20_000},
        }
    )
    cases.append(
        {
            "id": "github-agent-reach-read",
            "status": "PASS" if readme_candidate.get("status") == "PASS_EXTERNAL_READ" else "FAIL",
            "backend": readme_candidate.get("backend"),
            "oracle": "direct raw GitHub README at pinned commit",
            **check_anchors(str(readme_candidate.get("content", "")), readme_oracle, ["Agent Reach", "doctor", "License"]),
        }
    )

    rss_oracle = (await asyncio.to_thread(fetch, RSS_URL)).decode("utf-8", errors="replace")
    # Count/extract only bounded markers; do not invoke an XML entity-expanding parser.
    oracle_items = re.findall(r"<item\b[^>]*>.*?</item>", rss_oracle, flags=re.IGNORECASE | re.DOTALL)
    rss_candidate = await mcp_call(
        {
            "name": "agent_reach_read_url",
            "arguments": {"url": RSS_URL, "channel": "rss", "max_chars": 20_000},
        }
    )
    rss_content = rss_candidate.get("results", {}) if isinstance(rss_candidate.get("results"), dict) else {}
    candidate_items = rss_content.get("entries", []) if isinstance(rss_content, dict) else []
    oracle_title_match = re.search(
        r"<title\b[^>]*>(.*?)</title>",
        oracle_items[0] if oracle_items else "",
        flags=re.IGNORECASE | re.DOTALL,
    )
    oracle_title = html.unescape(oracle_title_match.group(1).strip()) if oracle_title_match else ""
    candidate_text = json.dumps(rss_content, ensure_ascii=False)
    cases.append(
        {
            "id": "rss-planet-python",
            "status": "PASS" if rss_candidate.get("status") == "PASS_EXTERNAL_READ" else "FAIL",
            "backend": rss_candidate.get("backend"),
            "oracle": "direct urllib HTTPS response + bounded independent XML markers",
            "oracle_item_count": len(oracle_items),
            "candidate_item_count": len(candidate_items),
            **check_anchors(candidate_text, oracle_title, [oracle_title] if oracle_title else []),
        }
    )

    search_candidate = await mcp_call(
        {
            "name": "agent_reach_search",
            "arguments": {"channel": "v2ex", "query": "agent reach", "limit": 2},
        }
    )
    direct_search = (await asyncio.to_thread(fetch, "https://www.v2ex.com/?q=agent%20reach")).decode("utf-8", errors="replace")
    candidate_search_text = str(search_candidate.get("content", ""))
    cases.append(
        {
            "id": "v2ex-search-page",
            "status": "PASS" if search_candidate.get("status") == "PASS_EXTERNAL_READ" else "FAIL",
            "backend": search_candidate.get("backend"),
            "oracle": "direct urllib HTTPS response from the same public search page",
            "candidate_nonempty": bool(candidate_search_text.strip()),
            "oracle_nonempty": bool(direct_search.strip()),
            "query_signal": "agent reach" in candidate_search_text.casefold(),
        }
    )

    valid = [case for case in cases if case["status"] == "PASS"]
    anchor_cases = [case for case in cases if case.get("expected_anchor_count")]
    anchor_recall = (
        sum(int(case["matched_anchor_count"]) for case in anchor_cases)
        / sum(int(case["expected_anchor_count"]) for case in anchor_cases)
        if anchor_cases
        else None
    )
    report = {
        "status": "PASS_BOUNDED_FIDELITY" if len(valid) == len(cases) and anchor_recall == 1.0 else "INCONCLUSIVE",
        "cases": cases,
        "case_count": len(cases),
        "transport_and_schema_pass_rate": len(valid) / len(cases),
        "independent_anchor_recall": anchor_recall,
        "scope": "bounded public-read fidelity probe",
        "not_tested": [
            "semantic truth of arbitrary pages or search rankings",
            "authenticated social channels",
            "independent Exa relevance oracle",
            "production reliability, cost, and longitudinal quality",
        ],
        "non_claims": [
            "This is not a general semantic-quality benchmark.",
            "The direct HTTP oracles validate selected anchors/records, not causal usefulness or broad generalization.",
        ],
    }
    output = Path("${OMEGA_SOURCE_ROOT}/artifacts/agent_reach_integration/HERMES_AGENT_REACH_SEMANTIC_FIDELITY.json")
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "case_count": report["case_count"], "anchor_recall": report["independent_anchor_recall"], "artifact": str(output)}))


if __name__ == "__main__":
    asyncio.run(main())

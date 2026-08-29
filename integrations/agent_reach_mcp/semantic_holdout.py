#!/usr/bin/env python3
"""Run an independent public-read semantic holdout for Omega Agent Reach."""

from __future__ import annotations

import asyncio
import hashlib
import html
import ipaddress
import json
import os
import re
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


ROOT = Path(__file__).resolve().parent
OMEGA_ROOT = ROOT.parents[1]
INPUTS = ROOT / "semantic_holdout_inputs_v1.json"
OUTPUT = OMEGA_ROOT / "artifacts/agent_reach_integration/HERMES_OMEGA_SEMANTIC_HOLDOUT_001.json"
SERVER = ROOT / "server.py"
PYTHON = Path(os.environ.get("AGENT_REACH_PYTHON", "/opt/data/.venvs/agent-reach-1.5.0/bin/python"))
SOURCE_COMMIT = "06c202b03400a7d31886bf4399213706da1a0324"
RAW_REQUESTS_README = "https://raw.githubusercontent.com/psf/requests/5460f467b02e49471c0fd6cfc9ca0adab6351f98/README.md"
MAX_ORACLE_BYTES = 2 * 1024 * 1024
FORBIDDEN_INPUT_KEYS = {
    "accepted",
    "anchor",
    "anchors",
    "critical",
    "expected",
    "family",
    "gold",
    "oracle",
    "status",
}
SUPPORTED_CHANNELS = {"web", "rss", "github", "bilibili", "v2ex", "youtube", "exa_search"}
EXPECTED_TOOLS = {"agent_reach_status", "agent_reach_read_url", "agent_reach_search", "omega_federation_status"}
WEB_ANCHORS = {
    "web-python-asyncio-task": ["asyncio", "Task", "gather"],
    "web-rfc-3986": ["Uniform Resource Identifier", "URI", "scheme"],
    "github-requests-read": ["Requests", "HTTP", "Apache-2.0"],
}
NOT_TESTED_CHANNELS = {
    "twitter": "explicit credentials are intentionally absent",
    "reddit": "backend/login not available in the zero-credential holdout",
    "facebook": "backend/login not available in the zero-credential holdout",
    "instagram": "backend/login not available in the zero-credential holdout",
    "xiaohongshu": "backend/login not available in the zero-credential holdout",
    "linkedin": "MCP/backend not configured",
    "xiaoyuzhou": "no bounded public backend selected",
    "xueqiu": "not selected for this holdout; current doctor warns",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _public_url(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("URL must be a string")
    parsed = urllib.parse.urlsplit(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("URL must be public HTTP(S)")
    if parsed.username or parsed.password:
        raise ValueError("URL userinfo is not allowed")
    host = parsed.hostname.casefold()
    if host in {"localhost", "localhost.localdomain"}:
        raise ValueError("localhost is not allowed")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_reserved
        or address.is_multicast
    ):
        raise ValueError("private or reserved address is not allowed")
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ""))


def validate_public_inputs(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(payload, dict) or not isinstance(payload.get("cases"), list):
        raise ValueError("holdout inputs must contain a cases list")
    if not isinstance(payload.get("protocol_id"), str) or not payload["protocol_id"]:
        raise ValueError("protocol_id is required")
    if type(payload.get("version")) is not int:
        raise ValueError("version must be an integer")
    validated: list[dict[str, Any]] = []
    seen: set[str] = set()
    allowed_case_keys = {"case_id", "channel", "operation", "url", "query", "max_chars", "limit"}
    for case in payload["cases"]:
        if not isinstance(case, dict):
            raise ValueError("each case must be an object")
        forbidden = FORBIDDEN_INPUT_KEYS.intersection(case)
        if forbidden:
            raise ValueError(f"oracle fields are forbidden in public inputs: {sorted(forbidden)}")
        unknown = set(case) - allowed_case_keys
        if unknown:
            raise ValueError(f"unknown case fields: {sorted(unknown)}")
        case_id = case.get("case_id")
        channel = case.get("channel")
        operation = case.get("operation")
        if not isinstance(case_id, str) or not case_id or case_id in seen:
            raise ValueError("case IDs must be unique non-empty strings")
        if channel not in SUPPORTED_CHANNELS or operation not in {"read_url", "search"}:
            raise ValueError(f"unsupported case route: {channel}/{operation}")
        if operation == "read_url":
            if "url" not in case:
                raise ValueError(f"read case missing URL: {case_id}")
            normalized = _public_url(case["url"])
            if "query" in case:
                raise ValueError(f"read case contains query: {case_id}")
        else:
            if not isinstance(case.get("query"), str) or not case["query"].strip() or len(case["query"]) > 500:
                raise ValueError(f"search case has invalid query: {case_id}")
            if "url" in case:
                raise ValueError(f"search case contains URL: {case_id}")
            normalized = None
        if "max_chars" in case and (type(case["max_chars"]) is not int or not 100 <= case["max_chars"] <= 20_000):
            raise ValueError(f"invalid max_chars: {case_id}")
        if "limit" in case and (type(case["limit"]) is not int or not 1 <= case["limit"] <= 5):
            raise ValueError(f"invalid limit: {case_id}")
        copied = dict(case)
        if normalized is not None:
            copied["url"] = normalized
        seen.add(case_id)
        validated.append(copied)
    if not validated:
        raise ValueError("holdout must contain at least one case")
    return validated


def extract_signal_body(content: str) -> str:
    return content.split("Markdown Content:", 1)[-1]


def query_phrase_signal(query: str, content: str) -> bool:
    terms = [term for term in re.findall(r"\w+", query.casefold()) if len(term) > 1]
    if not terms:
        return False
    body = extract_signal_body(content).casefold()
    pattern = r"\b" + r"\W+".join(re.escape(term) for term in terms) + r"\b"
    return re.search(pattern, body) is not None


def summarize_candidate(result: dict[str, Any], *, max_chars: int = 400) -> dict[str, Any]:
    content = result.get("content") if isinstance(result.get("content"), str) else ""
    results = result.get("results")
    if isinstance(results, list):
        result_count = len(results)
    elif isinstance(results, dict):
        entries = results.get("entries")
        result_count = len(entries) if isinstance(entries, list) else None
    else:
        result_count = result.get("result_count")
    summary: dict[str, Any] = {
        "status": result.get("status"),
        "backend": result.get("backend"),
        "integration_id": result.get("integration_id"),
        "implementation_root": result.get("implementation_root"),
        "untrusted_content": result.get("untrusted_content"),
        "content_chars": min(len(content), max_chars),
        "content_truncated_in_summary": len(content) > max_chars,
        "result_count": result_count,
    }
    if isinstance(result.get("reason"), str):
        summary["reason"] = result["reason"][:500]
    return summary


def rss_match_counts(candidate_entries: list[Any], oracle_records: list[dict[str, Any]]) -> dict[str, int]:
    candidate_titles = {
        normalize_text(str(entry.get("title", "")))
        for entry in candidate_entries
        if isinstance(entry, dict)
    }
    candidate_links = {
        str(entry.get("link", "")).strip()
        for entry in candidate_entries
        if isinstance(entry, dict) and str(entry.get("link", "")).strip()
    }
    oracle_titles = {
        normalize_text(str(entry.get("title", "")))
        for entry in oracle_records
        if isinstance(entry, dict) and str(entry.get("title", "")).strip()
    }
    oracle_links = {
        str(entry.get("link", "")).strip()
        for entry in oracle_records
        if isinstance(entry, dict) and str(entry.get("link", "")).strip()
    }
    return {
        "title_matches": len(candidate_titles.intersection(oracle_titles)),
        "link_matches": len(candidate_links.intersection(oracle_links)),
    }


def _decode(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


def fetch_url(
    url: str,
    *,
    accept: str = "*/*",
    extra_headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    headers = {"User-Agent": "omega-agent-reach-semantic-holdout/1.0", "Accept": accept}
    if extra_headers:
        forbidden_headers = {"authorization", "cookie", "proxy-authorization", "x-api-key"}
        if any(key.casefold() in forbidden_headers for key in extra_headers):
            raise ValueError("credential-bearing oracle headers are forbidden")
        headers.update(extra_headers)
    request = urllib.request.Request(
        _public_url(url),
        headers=headers,
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        data = response.read(MAX_ORACLE_BYTES + 1)
        if len(data) > MAX_ORACLE_BYTES:
            raise ValueError("oracle response too large")
        return {
            "status": response.status,
            "content_type": response.headers.get("content-type"),
            "data": data,
        }


def normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value))).strip().casefold()


def _result_for_nonpass(candidate: dict[str, Any]) -> str:
    status = candidate.get("status")
    if status == "UNVERIFIED_EXTERNAL_CONTENT":
        return "UNVERIFIED_EXTERNAL_CONTENT"
    if isinstance(status, str) and status.startswith("BLOCKED"):
        return "BLOCKED_EXTERNAL"
    if status in {"FAILED_EXTERNAL_READ", "INVALID_EXTERNAL_OUTPUT"}:
        return "INCONCLUSIVE"
    return "FAIL"


def _base_case(case: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    return {
        "case_id": case["case_id"],
        "channel": case["channel"],
        "operation": case["operation"],
        "candidate": summarize_candidate(candidate),
    }


def oracle_web(case: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    oracle_url = RAW_REQUESTS_README if case["case_id"] == "github-requests-read" else case["url"]
    report = _base_case(case, candidate)
    report["independent_oracle"] = "direct HTTPS source with fixed anchor set"
    try:
        oracle = fetch_url(oracle_url, accept="text/html,text/plain,*/*")
    except Exception as exc:
        report.update({"result": "BLOCKED_EXTERNAL", "oracle_status": "BLOCKED_EXTERNAL_ORACLE", "oracle_error": type(exc).__name__})
        return report
    oracle_text = _decode(oracle["data"])
    anchors = WEB_ANCHORS[case["case_id"]]
    expected = [anchor for anchor in anchors if anchor.casefold() in oracle_text.casefold()]
    candidate_text = candidate.get("content") if isinstance(candidate.get("content"), str) else ""
    matched = [anchor for anchor in expected if anchor.casefold() in candidate_text.casefold()]
    report.update(
        {
            "oracle_http_status": oracle["status"],
            "oracle_content_type": oracle["content_type"],
            "expected_anchor_count": len(expected),
            "matched_anchor_count": len(matched),
            "matched_anchor_labels": matched,
            "candidate_content_chars": len(candidate_text),
        }
    )
    if not expected:
        report.update({"result": "INVALID_ORACLE", "oracle_status": "INVALID_ORACLE"})
    elif candidate.get("status") == "PASS_EXTERNAL_READ":
        report["result"] = "PASS" if len(matched) == len(expected) else "FAIL"
    else:
        report["result"] = _result_for_nonpass(candidate)
    return report


def oracle_rss(case: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    report = _base_case(case, candidate)
    report["independent_oracle"] = "direct RSS XML with bounded item-title extraction"
    try:
        oracle = fetch_url(case["url"], accept="application/rss+xml,application/xml,text/xml,*/*")
    except Exception as exc:
        report.update({"result": "BLOCKED_EXTERNAL", "oracle_status": "BLOCKED_EXTERNAL_ORACLE", "oracle_error": type(exc).__name__})
        return report
    text = _decode(oracle["data"])
    items = re.findall(r"<item\b[^>]*>.*?</item>", text, flags=re.IGNORECASE | re.DOTALL)
    records: list[dict[str, Any]] = []
    for item in items[:10]:
        title_match = re.search(r"<title\b[^>]*>(.*?)</title>", item, flags=re.IGNORECASE | re.DOTALL)
        link_match = re.search(r"<link\b[^>]*>(.*?)</link>", item, flags=re.IGNORECASE | re.DOTALL)
        records.append(
            {
                "title": normalize_text(title_match.group(1)) if title_match else "",
                "link": normalize_text(link_match.group(1)) if link_match else "",
            }
        )
    results = candidate.get("results") if isinstance(candidate.get("results"), dict) else {}
    entries = results.get("entries") if isinstance(results, dict) else []
    matches = rss_match_counts(entries if isinstance(entries, list) else [], records)
    report.update(
        {
            "oracle_http_status": oracle["status"],
            "oracle_item_count": len(items),
            "candidate_item_count": len(entries) if isinstance(entries, list) else 0,
            "matched_title_count": matches["title_matches"],
            "matched_link_count": matches["link_matches"],
        }
    )
    if candidate.get("status") == "PASS_EXTERNAL_READ":
        report["result"] = "PASS" if matches["title_matches"] or matches["link_matches"] else "FAIL"
    else:
        report["result"] = _result_for_nonpass(candidate)
    return report


def oracle_github_search(case: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    report = _base_case(case, candidate)
    report["independent_oracle"] = "direct GitHub public API response, queried after candidate"
    endpoint = "https://api.github.com/search/repositories?" + urllib.parse.urlencode(
        {"q": case["query"], "per_page": case.get("limit", 3)}
    )
    try:
        oracle = fetch_url(endpoint, accept="application/vnd.github+json")
        payload = json.loads(_decode(oracle["data"]))
    except Exception as exc:
        report.update({"result": "BLOCKED_EXTERNAL", "oracle_status": "BLOCKED_EXTERNAL_ORACLE", "oracle_error": type(exc).__name__})
        return report
    oracle_names = {item.get("full_name") for item in payload.get("items", []) if isinstance(item, dict)}
    candidate_results = candidate.get("results") if isinstance(candidate.get("results"), list) else []
    candidate_names = {item.get("fullName") for item in candidate_results if isinstance(item, dict)}
    intersection = sorted(name for name in oracle_names.intersection(candidate_names) if name)
    report.update({"oracle_http_status": oracle["status"], "oracle_item_count": len(oracle_names), "candidate_item_count": len(candidate_results), "matching_repository_count": len(intersection)})
    if candidate.get("status") == "PASS_EXTERNAL_READ":
        report["result"] = "PASS" if intersection else "FAIL"
    else:
        report["result"] = _result_for_nonpass(candidate)
    return report


def oracle_bilibili(case: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    report = _base_case(case, candidate)
    report["independent_oracle"] = "direct Bilibili public search API response"
    endpoint = "https://api.bilibili.com/x/web-interface/search/type?" + urllib.parse.urlencode(
        {"search_type": "video", "keyword": case["query"], "page": 1}
    )
    try:
        oracle = fetch_url(
            endpoint,
            accept="application/json,*/*",
            extra_headers={
                "Referer": "https://search.bilibili.com/",
                "Origin": "https://search.bilibili.com",
            },
        )
        payload = json.loads(_decode(oracle["data"]))
    except Exception as exc:
        report.update({"result": "BLOCKED_EXTERNAL", "oracle_status": "BLOCKED_EXTERNAL_ORACLE", "oracle_error": type(exc).__name__})
        return report
    raw_results = payload.get("data", {}).get("result", []) if isinstance(payload, dict) else []
    titles = [normalize_text(str(item.get("title", ""))) for item in raw_results if isinstance(item, dict)]
    candidate_text = ""
    if isinstance(candidate.get("content"), str):
        candidate_text += candidate["content"]
    if candidate.get("results") is not None:
        candidate_text += json.dumps(candidate["results"], ensure_ascii=False)
    candidate_folded = normalize_text(candidate_text)
    matched = [title for title in titles if title and title in candidate_folded]
    report.update({"oracle_http_status": oracle["status"], "oracle_item_count": len(titles), "candidate_content_chars": len(candidate_text), "matching_title_count": len(matched)})
    if candidate.get("status") == "PASS_EXTERNAL_READ":
        report["result"] = "PASS" if matched else "INCONCLUSIVE"
    else:
        report["result"] = _result_for_nonpass(candidate)
    return report


def oracle_v2ex(case: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    report = _base_case(case, candidate)
    report["independent_oracle"] = "direct V2EX public page; relevance is not accepted from URL echo"
    try:
        oracle = fetch_url(case.get("url") or "https://www.v2ex.com/?" + urllib.parse.urlencode({"q": case["query"]}), accept="text/html,*/*")
    except Exception as exc:
        report.update({"result": "BLOCKED_EXTERNAL", "oracle_status": "BLOCKED_EXTERNAL_ORACLE", "oracle_error": type(exc).__name__})
        return report
    body = _decode(oracle["data"])
    report.update({"oracle_http_status": oracle["status"], "oracle_nonempty": bool(body.strip()), "query_phrase_signal_in_oracle": query_phrase_signal(case["query"], body)})
    if candidate.get("status") == "UNVERIFIED_EXTERNAL_CONTENT":
        report["result"] = "UNVERIFIED_EXTERNAL_CONTENT"
    elif candidate.get("status") == "PASS_EXTERNAL_READ":
        candidate_content = candidate.get("content") if isinstance(candidate.get("content"), str) else ""
        report["query_phrase_signal_in_candidate"] = query_phrase_signal(case["query"], candidate_content)
        report["result"] = "PASS" if report["query_phrase_signal_in_candidate"] else "FAIL"
    else:
        report["result"] = _result_for_nonpass(candidate)
    return report


def oracle_youtube_search(case: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    report = _base_case(case, candidate)
    report["independent_oracle"] = "direct YouTube search page availability; structural only, not semantic ranking"
    endpoint = "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": case["query"]})
    try:
        oracle = fetch_url(endpoint, accept="text/html,*/*")
    except Exception as exc:
        report.update({"result": "BLOCKED_EXTERNAL", "oracle_status": "BLOCKED_EXTERNAL_ORACLE", "oracle_error": type(exc).__name__})
        return report
    candidate_results = candidate.get("results") if isinstance(candidate.get("results"), list) else []
    report.update({"oracle_http_status": oracle["status"], "candidate_item_count": len(candidate_results), "semantic_scored": False})
    if candidate.get("status") == "PASS_EXTERNAL_READ" and candidate_results:
        report["result"] = "PASS_STRUCTURAL"
    else:
        report["result"] = _result_for_nonpass(candidate)
    return report


def oracle_youtube_metadata(case: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    report = _base_case(case, candidate)
    report["independent_oracle"] = "credential boundary; no cookies supplied"
    report["semantic_scored"] = False
    if candidate.get("status") == "BLOCKED_CREDENTIALS_REQUIRED":
        report["result"] = "BLOCKED_CREDENTIALS_REQUIRED"
    elif candidate.get("status") == "PASS_EXTERNAL_READ":
        report["result"] = "PASS_STRUCTURAL"
    else:
        report["result"] = _result_for_nonpass(candidate)
    return report


def oracle_exa(case: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    report = _base_case(case, candidate)
    report["independent_oracle"] = "none available in zero-credential holdout"
    report["semantic_scored"] = False
    report["result"] = "INCONCLUSIVE_NO_INDEPENDENT_ORACLE" if candidate.get("status") == "PASS_EXTERNAL_READ" else _result_for_nonpass(candidate)
    return report


def anchor_metrics(cases: list[dict[str, Any]]) -> dict[str, Any]:
    expected = matched = 0
    not_scored_cases: list[str] = []
    for case in cases:
        if "expected_anchor_count" not in case:
            continue
        candidate_value = case.get("candidate")
        candidate: dict[str, Any] = candidate_value if isinstance(candidate_value, dict) else {}
        if case.get("result") not in {"PASS", "FAIL"} or candidate.get("status") != "PASS_EXTERNAL_READ":
            not_scored_cases.append(str(case.get("case_id", "unknown")))
            continue
        expected += int(case.get("expected_anchor_count", 0))
        matched += int(case.get("matched_anchor_count", 0))
    return {
        "expected": expected,
        "matched": matched,
        "recall": matched / expected if expected else None,
        "not_scored_cases": not_scored_cases,
    }


def evaluate_case(case: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    if case["operation"] == "read_url" and case["channel"] in {"web", "github"}:
        return oracle_web(case, candidate)
    if case["channel"] == "rss":
        return oracle_rss(case, candidate)
    if case["channel"] == "github" and case["operation"] == "search":
        return oracle_github_search(case, candidate)
    if case["channel"] == "bilibili":
        return oracle_bilibili(case, candidate)
    if case["channel"] == "v2ex":
        return oracle_v2ex(case, candidate)
    if case["channel"] == "youtube" and case["operation"] == "search":
        return oracle_youtube_search(case, candidate)
    if case["channel"] == "youtube":
        return oracle_youtube_metadata(case, candidate)
    if case["channel"] == "exa_search":
        return oracle_exa(case, candidate)
    raise ValueError(f"no evaluator for {case['case_id']}")


def _candidate_arguments(case: dict[str, Any]) -> dict[str, Any]:
    if case["operation"] == "read_url":
        return {
            "url": case["url"],
            "channel": case["channel"],
            "max_chars": case.get("max_chars", 12_000),
            "limit": case.get("limit", 5),
        }
    return {"channel": case["channel"], "query": case["query"], "limit": case.get("limit", 5)}


async def run_candidate(case: dict[str, Any]) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="omega-semantic-holdout-candidate-") as home:
        env = {
            "HOME": home,
            "PATH": f"{PYTHON.parent}{os.pathsep}{os.environ.get('PATH', '')}",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
        }
        params = StdioServerParameters(command=str(PYTHON), args=[str(SERVER)], env=env, cwd=home)
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                tools = await session.list_tools()
                names = {tool.name for tool in tools.tools}
                if names != EXPECTED_TOOLS:
                    raise RuntimeError(f"unexpected candidate tool set: {sorted(names)}")
                call = await session.call_tool(
                    "agent_reach_read_url" if case["operation"] == "read_url" else "agent_reach_search",
                    _candidate_arguments(case),
                )
                if not call.content or not hasattr(call.content[0], "text"):
                    raise RuntimeError("candidate returned no JSON content")
                result = json.loads(call.content[0].text)
                if not isinstance(result, dict):
                    raise RuntimeError("candidate result is not an object")
                return result


async def main() -> int:
    payload = json.loads(INPUTS.read_text(encoding="utf-8"))
    cases = validate_public_inputs(payload)
    evaluated: list[dict[str, Any]] = []
    for case in cases:
        try:
            candidate = await run_candidate(case)
            evaluated.append(evaluate_case(case, candidate))
        except Exception as exc:
            evaluated.append(
                {
                    "case_id": case["case_id"],
                    "channel": case["channel"],
                    "operation": case["operation"],
                    "result": "INVALID_CANDIDATE_RUN",
                    "candidate_error": type(exc).__name__,
                }
            )

    result_counts = Counter(case.get("result") for case in evaluated)
    anchor = anchor_metrics(evaluated)
    semantic_scored = [case for case in evaluated if case.get("result") in {"PASS", "FAIL"} and case.get("semantic_scored", True)]
    report = {
        "status": "PASS_BOUNDED_SEMANTIC_HOLDOUT" if result_counts.get("FAIL", 0) == 0 and not any(result_counts.get(state, 0) for state in ("INCONCLUSIVE", "BLOCKED_EXTERNAL", "UNVERIFIED_EXTERNAL_CONTENT", "INVALID_CANDIDATE_RUN", "INCONCLUSIVE_NO_INDEPENDENT_ORACLE")) else "INCONCLUSIVE",
        "protocol_id": payload["protocol_id"],
        "version": payload["version"],
        "source": {
            "name": "Agent Reach",
            "version": "1.5.0",
            "commit": SOURCE_COMMIT,
        },
        "candidate": {
            "server_path": str(SERVER),
            "server_sha256": sha256_file(SERVER),
            "tool_surface": sorted(EXPECTED_TOOLS),
            "oracle_not_loaded_before_candidate": True,
            "candidate_cwd_isolated": True,
            "candidate_home_isolated": True,
            "ambient_credentials_propagated": False,
        },
        "inputs": {
            "path": str(INPUTS),
            "sha256": sha256_file(INPUTS),
            "case_count": len(cases),
            "oracle_fields_absent": True,
        },
        "cases": evaluated,
        "metrics": {
            "case_count": len(evaluated),
            "result_counts": dict(sorted(result_counts.items())),
            "semantic_scored_case_count": len(semantic_scored),
            "semantic_pass_count": sum(case.get("result") == "PASS" for case in semantic_scored),
            "semantic_fail_count": sum(case.get("result") == "FAIL" for case in semantic_scored),
            "semantic_pass_rate": (
                sum(case.get("result") == "PASS" for case in semantic_scored) / len(semantic_scored)
                if semantic_scored
                else None
            ),
            "independent_anchor_expected": anchor["expected"],
            "independent_anchor_matched": anchor["matched"],
            "independent_anchor_recall": anchor["recall"],
            "independent_anchor_not_scored_cases": anchor["not_scored_cases"],
            "structural_pass_count": sum(case.get("candidate", {}).get("status") == "PASS_EXTERNAL_READ" for case in evaluated),
        },
        "channel_summary": {
            channel: {
                "case_count": sum(case.get("channel") == channel for case in evaluated),
                "results": dict(sorted(Counter(case.get("result") for case in evaluated if case.get("channel") == channel).items())),
            }
            for channel in sorted({case.get("channel") for case in evaluated})
        },
        "not_tested_channels": NOT_TESTED_CHANNELS,
        "promotion": "HOLD_EXTERNAL_EVIDENCE",
        "scope": "independent public-read/search holdout; bounded local evidence only",
        "non_claims": [
            "This does not establish broad semantic generalization or ranking quality.",
            "Structural YouTube and no-oracle Exa cases are excluded from semantic promotion.",
            "Blocked/authenticated channels are not failures of the candidate quality metric.",
            "No production reliability, cost, longitudinal outcome, or human-usefulness claim.",
        ],
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "status": report["status"],
                "case_count": len(evaluated),
                "result_counts": report["metrics"]["result_counts"],
                "semantic_pass_rate": report["metrics"]["semantic_pass_rate"],
                "anchor_recall": report["metrics"]["independent_anchor_recall"],
                "artifact": str(OUTPUT),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))

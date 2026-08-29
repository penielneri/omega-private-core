from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import semantic_holdout  # noqa: E402
from semantic_holdout import (  # noqa: E402
    extract_signal_body,
    query_phrase_signal,
    summarize_candidate,
    validate_public_inputs,
    rss_match_counts,
)


class SemanticHoldoutContractTests(unittest.TestCase):
    def test_holdout_output_is_inside_omega_runtime(self):
        self.assertEqual(
            semantic_holdout.OUTPUT.parent,
            Path("${OMEGA_SOURCE_ROOT}/artifacts/agent_reach_integration").resolve(),
        )

    def test_public_inputs_are_oracle_free_and_unique(self):
        payload = {
            "protocol_id": "p",
            "version": 1,
            "cases": [
                {
                    "case_id": "c1",
                    "channel": "web",
                    "operation": "read_url",
                    "url": "https://example.com/a",
                    "max_chars": 100,
                }
            ],
        }
        validated = validate_public_inputs(payload)
        self.assertEqual(len(validated), 1)
        self.assertNotIn("expected", validated[0])
        self.assertNotIn("gold", validated[0])

    def test_public_inputs_reject_private_targets_and_oracle_fields(self):
        payload = {
            "protocol_id": "p",
            "version": 1,
            "cases": [
                {
                    "case_id": "c1",
                    "channel": "web",
                    "operation": "read_url",
                    "url": "http://127.0.0.1/private",
                    "expected": "must not be accepted",
                }
            ],
        }
        with self.assertRaises(ValueError):
            validate_public_inputs(payload)

    def test_query_signal_ignores_jina_url_source_header(self):
        content = "URL Source: https://www.v2ex.com/?q=agent+reach\n\nMarkdown Content:\nV2EX home"
        self.assertEqual(extract_signal_body(content).strip(), "V2EX home")
        self.assertFalse(query_phrase_signal("agent reach", content))

    def test_rss_match_accepts_stable_link_when_title_changes(self):
        candidate = [{"title": "new title", "link": "https://example.test/item"}]
        oracle = [{"title": "old title", "link": "https://example.test/item"}]
        result = rss_match_counts(candidate, oracle)
        self.assertEqual(result["title_matches"], 0)
        self.assertEqual(result["link_matches"], 1)

    def test_oracle_fetch_accepts_public_headers(self):
        class FakeResponse:
            status = 200
            headers = {"content-type": "application/json"}

            def read(self, _limit):
                return b"{}"

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        with patch.object(semantic_holdout.urllib.request, "urlopen", return_value=FakeResponse()) as opener:
            semantic_holdout.fetch_url(
                "https://example.com",
                accept="application/json",
                extra_headers={"Referer": "https://search.bilibili.com/"},
            )
        request = opener.call_args.args[0]
        self.assertEqual(request.get_header("Referer"), "https://search.bilibili.com/")

    def test_oracle_fetch_rejects_credential_headers(self):
        with self.assertRaises(ValueError):
            semantic_holdout.fetch_url(
                "https://example.com",
                extra_headers={"Cookie": "session=secret"},
            )

    def test_youtube_metadata_success_is_structural_not_failure(self):
        candidate = {
            "status": "PASS_EXTERNAL_READ",
            "backend": "yt-dlp",
            "content": "metadata",
        }
        result = semantic_holdout.oracle_youtube_metadata(
            {"case_id": "youtube-bunny-metadata", "channel": "youtube", "operation": "read_url"},
            candidate,
        )
        self.assertEqual(result["result"], "PASS_STRUCTURAL")
        self.assertFalse(result["semantic_scored"])

    def test_anchor_metrics_ignore_blocked_candidate_cases(self):
        result = semantic_holdout.anchor_metrics(
            [
                {
                    "case_id": "ok",
                    "result": "PASS",
                    "candidate": {"status": "PASS_EXTERNAL_READ"},
                    "expected_anchor_count": 2,
                    "matched_anchor_count": 2,
                },
                {
                    "case_id": "blocked",
                    "result": "INCONCLUSIVE",
                    "candidate": {"status": "FAILED_EXTERNAL_READ"},
                    "expected_anchor_count": 2,
                    "matched_anchor_count": 0,
                },
            ]
        )
        self.assertEqual(result["expected"], 2)
        self.assertEqual(result["matched"], 2)
        self.assertEqual(result["recall"], 1.0)
        self.assertEqual(result["not_scored_cases"], ["blocked"])

    def test_candidate_summary_is_bounded_and_structured(self):
        summary = summarize_candidate(
            {"status": "PASS_EXTERNAL_READ", "content": "x" * 1000},
            max_chars=100,
        )
        self.assertEqual(summary["status"], "PASS_EXTERNAL_READ")
        self.assertLessEqual(summary["content_chars"], 100)
        self.assertNotIn("content", summary)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import server


class OmegaAgentReachMCPTests(unittest.TestCase):
    def test_response_identifies_omega_consolidated_implementation(self):
        result = server._response("PASS_LOCAL", channel="web")
        self.assertEqual(result["integration_id"], "omega.agent-reach.mcp")
        self.assertEqual(result["implementation_root"], "hermes-omega-runtime/integrations/agent_reach_mcp")

    def test_omega_federation_status_is_catalog_only(self):
        catalog = {
            "schema_version": 1,
            "catalog_id": "TEST-CATALOG",
            "safety": {
                "catalog_external_execution": False,
                "catalog_external_write_scope": [],
                "credential_values_emitted": False,
                "credential_values_propagated": False,
            },
            "components": [
                {
                    "component_id": "mcp.gbrain",
                    "status": "ACTIVE_READ_ONLY_VERIFIED",
                    "safe_capabilities": ["recall"],
                    "blocked_capabilities": ["remember"],
                }
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "catalog.json"
            path.write_text(json.dumps(catalog), encoding="utf-8")
            with patch.object(server, "CATALOG_PATH", path):
                result = server.omega_federation_status()

        self.assertEqual(result["status"], "PASS_LOCAL_CATALOG")
        self.assertEqual(result["results"]["components"][0]["component_id"], "mcp.gbrain")
        self.assertEqual(result["external_write_scope"], [])

    def test_federation_status_rejects_duplicate_component_ids(self):
        catalog = {"schema_version": 1, "components": [{"component_id": "mcp.same"}, {"component_id": "mcp.same"}]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "catalog.json"
            path.write_text(json.dumps(catalog), encoding="utf-8")
            with patch.object(server, "CATALOG_PATH", path):
                result = server.omega_federation_status()
        self.assertEqual(result["status"], "BLOCKED_LOCAL_CATALOG")

    def test_federation_status_rejects_symlink_catalog(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "target.json"
            target.write_text(json.dumps({"schema_version": 1, "components": []}), encoding="utf-8")
            link = Path(directory) / "catalog.json"
            link.symlink_to(target)
            with patch.object(server, "CATALOG_PATH", link):
                result = server.omega_federation_status()
        self.assertEqual(result["status"], "BLOCKED_LOCAL_CATALOG")

    def test_federation_status_rejects_unhashable_component_id(self):
        catalog = {
            "schema_version": 1,
            "catalog_id": "TEST-CATALOG",
            "safety": {
                "catalog_external_execution": False,
                "catalog_external_write_scope": [],
                "credential_values_emitted": False,
                "credential_values_propagated": False,
            },
            "components": [{"component_id": ["mcp.bad"]}],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "catalog.json"
            path.write_text(json.dumps(catalog), encoding="utf-8")
            with patch.object(server, "CATALOG_PATH", path):
                result = server.omega_federation_status()
        self.assertEqual(result["status"], "BLOCKED_LOCAL_CATALOG")

    def test_federation_status_rejects_empty_component_id(self):
        catalog = {
            "schema_version": 1,
            "catalog_id": "TEST-CATALOG",
            "safety": {
                "catalog_external_execution": False,
                "catalog_external_write_scope": [],
                "credential_values_emitted": False,
                "credential_values_propagated": False,
            },
            "components": [{"component_id": ""}],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "catalog.json"
            path.write_text(json.dumps(catalog), encoding="utf-8")
            with patch.object(server, "CATALOG_PATH", path):
                result = server.omega_federation_status()
        self.assertEqual(result["status"], "BLOCKED_LOCAL_CATALOG")

    def test_federation_status_rejects_oversized_catalog_response(self):
        catalog = {
            "schema_version": 1,
            "catalog_id": "TEST-CATALOG",
            "safety": {
                "catalog_external_execution": False,
                "catalog_external_write_scope": [],
                "credential_values_emitted": False,
                "credential_values_propagated": False,
            },
            "components": [{"component_id": "mcp.large", "description": "x" * 50_001}],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "catalog.json"
            path.write_text(json.dumps(catalog), encoding="utf-8")
            with patch.object(server, "CATALOG_PATH", path):
                result = server.omega_federation_status()
        self.assertEqual(result["status"], "BLOCKED_LOCAL_CATALOG")

    def test_public_url_validation_blocks_private_and_credential_targets(self):
        for url in (
            "http://127.0.0.1/admin",
            "http://localhost/admin",
            "http://10.0.0.1/private",
            "https://user:password@example.com/private",
        ):
            result = server.agent_reach_read_url(url)
            self.assertEqual(result["status"], "BLOCKED_INVALID_INPUT")

    def test_read_url_is_bounded_and_marks_content_untrusted(self):
        seen = []

        class FakeWeb:
            def read(self, url):
                seen.append(url)
                return "x" * 1000

        with patch.object(server, "WebChannel", FakeWeb):
            result = server.agent_reach_read_url(
                "https://example.com/article", channel="web", max_chars=100
            )

        self.assertEqual(seen, ["https://example.com/article"])
        self.assertEqual(result["status"], "PASS_EXTERNAL_READ")
        self.assertEqual(result["backend"], "Jina Reader")
        self.assertTrue(result["untrusted_content"])
        self.assertLessEqual(len(result["content"]), 100)
        self.assertIn("TRUNCATED", result["content"])

    def test_search_v2ex_uses_jina_search_page_and_returns_content(self):
        seen = []

        class FakeWeb:
            def read(self, url):
                seen.append(url)
                return "V2EX search result for omega"

        with patch.object(server, "WebChannel", FakeWeb):
            result = server.agent_reach_search("v2ex", "omega", limit=3)

        self.assertEqual(result["status"], "PASS_EXTERNAL_READ")
        self.assertEqual(result["backend"], "Jina Reader via V2EX search page")
        self.assertEqual(seen, ["https://www.v2ex.com/?q=omega"])
        self.assertEqual(result["result_count"], None)

    def test_v2ex_search_does_not_accept_query_echo_in_url_header(self):
        class FakeWeb:
            def read(self, _url):
                return "URL Source: https://www.v2ex.com/?q=agent+reach\\n\\nMarkdown Content:\\nV2EX home Today Top 10"

        with patch.object(server, "WebChannel", FakeWeb):
            result = server.agent_reach_search("v2ex", "agent reach", limit=2)

        self.assertEqual(result["status"], "UNVERIFIED_EXTERNAL_CONTENT")

    def test_v2ex_search_with_separated_query_terms_is_unverified(self):
        class FakeWeb:
            def read(self, _url):
                return "Agent appears in one section; Reach appears in another unrelated section"

        with patch.object(server, "WebChannel", FakeWeb):
            result = server.agent_reach_search("v2ex", "agent reach", limit=2)

        self.assertEqual(result["status"], "UNVERIFIED_EXTERNAL_CONTENT")

    def test_v2ex_search_without_query_signal_is_unverified(self):
        class FakeWeb:
            def read(self, _url):
                return "V2EX home Today Top 10"

        with patch.object(server, "WebChannel", FakeWeb):
            result = server.agent_reach_search("v2ex", "agent reach", limit=2)

        self.assertEqual(result["status"], "UNVERIFIED_EXTERNAL_CONTENT")
        self.assertNotIn("content", result)

    def test_jina_cached_snapshot_is_not_accepted_as_current_content(self):
        class FakeWeb:
            def read(self, _url):
                return "Warning: This is a cached snapshot of the original page."

        with patch.object(server, "WebChannel", FakeWeb):
            result = server.agent_reach_read_url(
                "https://example.com/article", channel="web", max_chars=1_000
            )

        self.assertEqual(result["status"], "UNVERIFIED_EXTERNAL_CONTENT")
        self.assertNotIn("content", result)

    def test_rss_output_is_structured_and_bounded(self):
        class FakeFeed:
            feed = {"title": "Planet Python", "link": "https://planetpython.org/"}
            entries = [
                {
                    "title": "item",
                    "link": "https://example.com/item",
                    "published": "today",
                    "summary": "summary " * 1000,
                }
                for _ in range(3)
            ]
            bozo = False

        fake_feedparser = SimpleNamespace(parse=lambda _raw: FakeFeed())
        with patch.object(server, "_http_bytes", return_value=b"rss"), patch.dict(
            sys.modules, {"feedparser": fake_feedparser}
        ):
            result = server.agent_reach_read_url(
                "https://planetpython.org/rss20.xml",
                channel="rss",
                max_chars=1_000,
                limit=3,
            )

        self.assertEqual(result["status"], "PASS_EXTERNAL_READ")
        self.assertIsInstance(result["results"], dict)
        self.assertLessEqual(
            len(json.dumps(result["results"], ensure_ascii=False)),
            1_000,
        )
        self.assertTrue(result["truncated"])

    def test_command_backend_never_uses_shell_and_strips_sensitive_environment(self):
        calls = []

        def fake_runner(argv, **kwargs):
            calls.append((argv, kwargs))
            return SimpleNamespace(
                returncode=0,
                stdout=json.dumps([{"fullName": "owner/repo"}]),
                stderr="",
            )

        with patch.dict(
            os.environ,
            {
                "GH_TOKEN": "gh-secret",
                "OPENAI_API_KEY": "sk-secret",
                "HTTP_PROXY": "http://user:password@example.com:8080",
            },
            clear=False,
        ), patch.object(server.shutil, "which", return_value="/usr/bin/gh"), patch.object(
            server.subprocess, "run", side_effect=fake_runner
        ):
            result = server.agent_reach_search("github", "omega", limit=2)

        self.assertEqual(result["status"], "PASS_EXTERNAL_READ")
        self.assertEqual(len(calls), 1)
        argv, kwargs = calls[0]
        self.assertEqual(argv[:3], ["/usr/bin/gh", "search", "repos"])
        self.assertFalse(kwargs["shell"])
        self.assertNotIn("GH_TOKEN", kwargs["env"])
        self.assertNotIn("OPENAI_API_KEY", kwargs["env"])
        self.assertNotIn("HTTP_PROXY", kwargs["env"])

    def test_opencli_requires_connected_browser_before_command(self):
        state = SimpleNamespace(ready=False, hint="extension is disconnected")
        with patch.object(server, "_tool_path", return_value="/usr/bin/opencli"), patch(
            "agent_reach.backends.opencli_status", return_value=state
        ), patch.object(server, "_run_readonly") as runner:
            result = server.agent_reach_search("facebook", "omega", limit=2)

        self.assertEqual(result["status"], "BLOCKED_BACKEND_UNAVAILABLE")
        runner.assert_not_called()

    def test_exa_rest_is_opt_in_and_key_stays_out_of_url_and_body(self):
        class FakeResponse:
            status = 200
            headers = {"content-type": "application/json"}

            def read(self, _limit):
                return json.dumps(
                    {
                        "results": [
                            {
                                "title": "Example",
                                "url": "https://example.com",
                                "highlights": ["public result"],
                            }
                        ]
                    }
                ).encode()

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        with patch.dict(
            os.environ,
            {"OMEGA_EXA_REST_ENABLED": "1", "EXA_API_KEY": "opaque-test-key"},
            clear=False,
        ), patch.object(
            server.urllib.request, "urlopen", return_value=FakeResponse()
        ) as opener:
            result = server.agent_reach_search("exa_search", "python", limit=2)

        self.assertEqual(result["status"], "PASS_EXTERNAL_READ")
        self.assertEqual(result["backend"], "Exa REST API")
        request = opener.call_args.args[0]
        self.assertNotIn("opaque-test-key", request.full_url)
        self.assertNotIn("opaque-test-key", request.data.decode())
        self.assertEqual(request.get_header("X-api-key"), "opaque-test-key")

    def test_exa_rest_key_without_explicit_enable_does_not_activate_backend(self):
        with patch.dict(
            os.environ,
            {"EXA_API_KEY": "opaque-test-key"},
            clear=True,
        ), patch.object(server, "_tool_path", return_value=None), patch.object(
            server.urllib.request, "urlopen"
        ) as opener:
            result = server.agent_reach_search("exa_search", "python", limit=2)

        self.assertEqual(result["status"], "BLOCKED_BACKEND_UNAVAILABLE")
        opener.assert_not_called()

    def test_v2ex_uses_exa_fallback_only_after_unverified_page(self):
        class FakeWeb:
            def read(self, _url):
                return "V2EX home Today Top 10"

        fallback = {
            "status": "PASS_EXTERNAL_READ",
            "backend": "Exa REST API",
            "results": [{"url": "https://www.v2ex.com/t/1"}],
            "result_count": 1,
        }
        with patch.dict(
            os.environ,
            {"OMEGA_V2EX_EXA_FALLBACK_ENABLED": "1"},
            clear=False,
        ), patch.object(server, "WebChannel", FakeWeb), patch.object(
            server, "_search_exa", return_value=fallback
        ) as exa:
            result = server.agent_reach_search("v2ex", "agent reach", limit=2)

        self.assertEqual(result["status"], "PASS_EXTERNAL_READ")
        self.assertEqual(result["backend"], "Exa REST API (site:v2ex.com fallback)")
        self.assertEqual(result["source_channel"], "v2ex")
        exa.assert_called_once_with("site:v2ex.com agent reach", 2)

    def test_youtube_read_uses_no_formats_guard_and_explicit_browser_source(self):
        metadata = json.dumps({"id": "video", "title": "Example", "uploader": "uploader"})
        with patch.dict(
            os.environ,
            {"OMEGA_YTDLP_COOKIES_FROM_BROWSER": "chrome:Default"},
            clear=False,
        ), patch.object(server, "_tool_path", return_value="/venv/bin/yt-dlp"), patch.object(
            server, "_run_readonly", return_value=(metadata, None)
        ) as runner:
            result = server.agent_reach_read_url(
                "https://www.youtube.com/watch?v=aqz-KE-bpKQ",
                channel="youtube",
                max_chars=2_000,
            )

        self.assertEqual(result["status"], "PASS_EXTERNAL_READ")
        argv = runner.call_args.args[0]
        self.assertIn("--ignore-no-formats-error", argv)
        self.assertIn("--cookies-from-browser", argv)
        self.assertIn("chrome:Default", argv)

    def test_youtube_cookie_file_path_is_explicit_and_not_read_by_omega(self):
        with tempfile.TemporaryDirectory() as directory:
            cookie_file = Path(directory) / "cookies.txt"
            cookie_file.write_text("secret-cookie-fixture", encoding="utf-8")
            cookie_file.chmod(0o600)
            with patch.dict(
                os.environ,
                {"OMEGA_YTDLP_COOKIES_FILE": str(cookie_file)},
                clear=False,
            ):
                args = server._youtube_cookie_args()

        self.assertEqual(args, ["--cookies", str(cookie_file)])

    def test_youtube_auth_challenge_is_blocked_without_claiming_success(self):
        with patch.object(server, "_tool_path", return_value="/venv/bin/yt-dlp"), patch.object(
            server,
            "_run_readonly",
            return_value=("", "ERROR: Sign in to confirm you’re not a bot; use --cookies"),
        ):
            result = server.agent_reach_read_url(
                "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                channel="youtube",
                max_chars=1_000,
            )

        self.assertEqual(result["status"], "BLOCKED_CREDENTIALS_REQUIRED")
        self.assertNotIn("content", result)

    def test_github_public_api_fallback_is_bounded_and_read_only(self):
        payload = {
            "items": [
                {
                    "full_name": "owner/repo",
                    "description": "public result",
                    "html_url": "https://github.com/owner/repo",
                    "stargazers_count": 7,
                }
            ]
        }
        with patch.object(server.shutil, "which", return_value=None), patch.object(
            server, "_http_bytes", return_value=json.dumps(payload).encode()
        ):
            result = server.agent_reach_search("github", "omega", limit=2)

        self.assertEqual(result["status"], "PASS_EXTERNAL_READ")
        self.assertEqual(result["backend"], "GitHub public API")
        self.assertEqual(result["result_count"], 1)
        self.assertEqual(result["results"][0]["fullName"], "owner/repo")
        self.assertEqual(result["external_write_scope"], [])

    def test_invalid_and_unsupported_requests_fail_closed(self):
        invalid = server.agent_reach_search("github", "--help", limit=3)
        self.assertEqual(invalid["status"], "BLOCKED_INVALID_INPUT")

        unsupported = server.agent_reach_search("linkedin", "people", limit=3)
        self.assertEqual(unsupported["status"], "BLOCKED_BACKEND_UNAVAILABLE")
        self.assertIn("status", unsupported["reason"])

    def test_status_uses_read_only_config_and_no_install_surface(self):
        class FakeConfig:
            def __init__(self, *, read_only=False):
                self.read_only = read_only

        class FakeAgentReach:
            def __init__(self, config):
                self.config = config

            def doctor(self):
                return {
                    "web": {
                        "status": "ok",
                        "name": "web",
                        "message": "ok",
                        "tier": 0,
                        "backends": ["Jina Reader"],
                        "active_backend": "Jina Reader",
                    }
                }

        with patch.object(server, "Config", FakeConfig), patch.object(
            server, "AgentReach", FakeAgentReach
        ):
            result = server.agent_reach_status()

        self.assertEqual(result["status"], "PASS_LOCAL")
        self.assertTrue(result["channels"]["web"]["active_backend"])
        self.assertNotIn("install", server.EXPOSED_OPERATIONS)
        self.assertNotIn("publish", server.EXPOSED_OPERATIONS)


if __name__ == "__main__":
    unittest.main()

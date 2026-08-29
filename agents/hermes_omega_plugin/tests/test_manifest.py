from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path


PLUGIN_ROOT = Path(__file__).resolve().parents[1]


class OmegaReleaseManifestTests(unittest.TestCase):
    def test_checked_in_release_manifest_is_closed_and_valid(self) -> None:
        from manifest import verify_manifest

        value = json.loads((PLUGIN_ROOT / "RELEASE-MANIFEST.json").read_text())
        result = verify_manifest(PLUGIN_ROOT, value)
        self.assertTrue(result["ok"], result)

    def test_manifest_rejects_unexpected_file_symlink_and_traversal(self) -> None:
        from manifest import build_manifest, verify_manifest

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.txt").write_text("a", encoding="utf-8")
            value = build_manifest(root)
            self.assertTrue(verify_manifest(root, value)["ok"])
            (root / "extra.txt").write_text("x", encoding="utf-8")
            self.assertFalse(verify_manifest(root, value)["ok"])
            (root / "extra.txt").unlink()
            (root / "link").symlink_to(root / "a.txt")
            self.assertFalse(verify_manifest(root, value)["ok"])
            value["entries"].append(
                {"path": "../escape", "bytes": 1, "sha256": "a" * 64}
            )
            self.assertFalse(verify_manifest(root, value)["ok"])


if __name__ == "__main__":
    unittest.main()

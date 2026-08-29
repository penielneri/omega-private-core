from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import manifest


class ManifestTests(unittest.TestCase):
    def test_checked_in_manifest_is_closed(self):
        value = json.loads((manifest.ROOT / manifest.MANIFEST_NAME).read_text(encoding="utf-8"))
        result = manifest.verify_manifest(value)
        self.assertTrue(result["ok"], result)

    def test_manifest_rejects_unexpected_and_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.txt").write_text("a", encoding="utf-8")
            original_root = manifest.ROOT
            original_files = manifest.RELEASE_FILES
            try:
                manifest.ROOT = root
                manifest.RELEASE_FILES = ("a.txt",)
                value = manifest.build_manifest()
                self.assertTrue(manifest.verify_manifest(value)["ok"])
                (root / "extra.txt").write_text("x", encoding="utf-8")
                self.assertFalse(manifest.verify_manifest(value)["ok"])
                value["entries"].append({"path": "../escape", "bytes": 1, "sha256": "a" * 64})
                self.assertFalse(manifest.verify_manifest(value)["ok"])
            finally:
                manifest.ROOT = original_root
                manifest.RELEASE_FILES = original_files

    def test_manifest_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.txt").write_text("a", encoding="utf-8")
            link = root / "link.txt"
            try:
                link.symlink_to(root / "a.txt")
            except OSError:
                self.skipTest("symlinks unavailable")
            original_root = manifest.ROOT
            original_files = manifest.RELEASE_FILES
            try:
                manifest.ROOT = root
                manifest.RELEASE_FILES = ("a.txt",)
                value = manifest.build_manifest()
                self.assertFalse(manifest.verify_manifest(value)["ok"])
            finally:
                manifest.ROOT = original_root
                manifest.RELEASE_FILES = original_files


if __name__ == "__main__":
    unittest.main()

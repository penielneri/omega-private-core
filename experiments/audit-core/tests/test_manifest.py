from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hermes_omega_audit_core.manifest import build_manifest, verify_manifest


class ManifestTests(unittest.TestCase):
    def test_closed_set_manifest_rejects_unexpected_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.txt").write_text("alpha\n")
            manifest = build_manifest(root)
            self.assertTrue(verify_manifest(root, manifest).ok)

            (root / "extra.txt").write_text("unexpected\n")
            result = verify_manifest(root, manifest)

            self.assertFalse(result.ok)
            self.assertEqual(result.unexpected, ("extra.txt",))


if __name__ == "__main__":
    unittest.main()

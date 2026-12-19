"""Exercise tag validation and artifact staging against a temporary Git repository."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/release.py"
SPEC = importlib.util.spec_from_file_location("release", SCRIPT)
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)


class ReleaseContract(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.git("init", "-q")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-q", "--allow-empty", "-m", "test: fixture")
        self.sha = self.git("rev-parse", "HEAD").strip()
        self.tag = "v0.1.0-test.1"
        self.git("tag", self.tag)
        self.addCleanup(patch.stopall)
        patch.object(release, "ROOT", self.root).start()
        patch.dict(os.environ, GITHUB_REF_TYPE="tag", GITHUB_REF_NAME=self.tag,
                   GITHUB_SHA=self.sha, GITHUB_OUTPUT=str(self.root / "out")).start()
        (self.root / "release.toml").write_text(
            'binary = "fixture"\n[[targets]]\nrunner = "ubuntu-24.04"\n'
            'triple = "x86_64-unknown-linux-gnu"\n', encoding="utf-8"
        )

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True)

    def test_exact_tag(self):
        self.assertEqual(release.exact_tag(), self.tag)
        with patch.dict(os.environ, GITHUB_REF_TYPE="branch"):
            with self.assertRaises(ValueError):
                release.exact_tag()
        with patch.dict(os.environ, GITHUB_REF_NAME="v0.1.0-01"):
            with self.assertRaises(ValueError):
                release.exact_tag()
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-q", "--allow-empty", "-m", "test: different commit")
        with self.assertRaises(ValueError):
            release.exact_tag()

    def test_matrix_requires_native_runner(self):
        release.preflight()
        self.assertIn('ubuntu-24.04', (self.root / "out").read_text())
        config = self.root / "release.toml"
        config.write_text(config.read_text().replace("ubuntu-24.04", "windows-2025"))
        with self.assertRaises(ValueError):
            release.read_release()

    def test_stage_rejects_missing_archive_and_lists_exact_assets(self):
        archives = self.root / "artifacts/binaries"
        archives.mkdir(parents=True)
        evidence = self.root / "artifacts/evidence"
        evidence.mkdir()
        (evidence / "sbom.cdx.json").write_text(json.dumps({
            "bomFormat": "CycloneDX", "components": [{"type": "library", "version": "1"}]
        }))
        with self.assertRaises(ValueError):
            release.stage()
        name = f"fixture-{self.tag}-x86_64-unknown-linux-gnu.tar.gz"
        (archives / name).write_bytes(b"fixture archive")
        release.stage()
        manifests = (self.root / "dist/checksums.txt").read_text()
        self.assertIn(f"{hashlib.sha256(b'fixture archive').hexdigest()}  {name}", manifests)
        self.assertIn("sbom.cdx.json", manifests)
        output = (self.root / "out").read_text()
        self.assertIn("dist/checksums.txt.asc", output)
        self.assertIn(f"dist/{name}", output)


if __name__ == "__main__":
    unittest.main()

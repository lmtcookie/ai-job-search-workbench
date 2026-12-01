"""Packaging tests: LF normalisation and byte-identical release artefacts."""
import hashlib
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from common import ROOT

SKILL_DIR = "skills/job-search-workbench"
sys.path.insert(0, str(ROOT / "tools"))
import build_release  # noqa: E402


class PackagingTest(unittest.TestCase):
    def test_gitattributes_normalises_lf(self):
        text = (ROOT / ".gitattributes").read_text(encoding="utf-8")
        self.assertIn("text=auto eol=lf", text)
        self.assertIn("*.zip binary", text)

    def test_no_crlf_in_text_sources(self):
        offenders = []
        for pattern in ("*.py", "*.md", "*.txt", "*.yml", ".gitignore", ".gitattributes"):
            for path in ROOT.rglob(pattern):
                if ".git" in path.parts or not path.is_file():
                    continue
                if b"\r\n" in path.read_bytes():
                    offenders.append(str(path.relative_to(ROOT)))
        self.assertEqual(offenders, [], offenders[:5])

    def test_build_is_byte_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = build_release.build("HEAD", tmp)
            self.assertTrue(manifest["byte_identical"])
            version = manifest["version"]
            skill = Path(tmp) / ("job-search-workbench-%s-skill.zip" % version)
            source = Path(tmp) / ("ai-job-search-workbench-%s-source.zip" % version)
            chat = Path(tmp) / ("AI-Job-Search-Workbench-%s-Chat-Instructions.md" % version)
            for artefact in (skill, source, chat):
                self.assertTrue(artefact.is_file(), artefact)

            with zipfile.ZipFile(skill) as zs:
                self.assertIsNone(zs.testzip())
                members = {n: zs.read(n) for n in zs.namelist()}
            with zipfile.ZipFile(source) as zsrc:
                source_members = {n: zsrc.read(n) for n in zsrc.namelist()}
            self.assertEqual(len(members), 5)
            for name, data in members.items():
                source_name = "ai-job-search-workbench/%s/%s" % (SKILL_DIR, name.split("/", 1)[1])
                self.assertIn(source_name, source_members)
                self.assertEqual(data, source_members[source_name], name)
                self.assertNotIn(b"\r\n", data, name)

    def test_manifest_hashes_match_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = build_release.build("HEAD", tmp)
            version = manifest["version"]
            skill = Path(tmp) / ("job-search-workbench-%s-skill.zip" % version)
            recorded = manifest["skill_files"]
            self.assertEqual(len(recorded), 5)
            with zipfile.ZipFile(skill) as zs:
                for name, digest in recorded.items():
                    self.assertEqual(hashlib.sha256(zs.read(name)).hexdigest(), digest, name)


if __name__ == "__main__":
    unittest.main()

"""Documentation consistency and privacy checks."""
import json
import re
import unittest
from pathlib import Path

from common import ROOT

VERSION = "2.0.2"
REQUIRED = ["README.md", "AGENTS.md", "CHAT.md", "PUBLISH.md", "CHANGELOG.md",
            "SECURITY.md", "INSTALL.md", "TEST_REPORT.md", "LICENSE",
            "requirements.txt", ".gitignore", ".gitattributes",
            ".github/workflows/test.yml",
            "tools/build_release.py",
            "skills/job-search-workbench/SKILL.md",
            "skills/job-search-workbench/references/fields.md",
            "skills/job-search-workbench/references/profile.md",
            "skills/job-search-workbench/scripts/workbench.py",
            "skills/job-search-workbench/scripts/export_views.py",
            "tests/privacy_scan.py"]


class DocsTest(unittest.TestCase):
    def test_required_files_exist(self):
        for name in REQUIRED:
            self.assertTrue((ROOT / name).is_file(), name)

    def test_version_is_consistent(self):
        paths = {
            "README.md": ROOT / "README.md",
            "AGENTS.md": ROOT / "AGENTS.md",
            "CHAT.md": ROOT / "CHAT.md",
            "SKILL.md": ROOT / "skills/job-search-workbench/SKILL.md",
        }
        for name, path in paths.items():
            self.assertIn(VERSION, path.read_text(encoding="utf-8"), name)
        script = ROOT / "skills/job-search-workbench/scripts/export_views.py"
        self.assertIn('VERSION = "%s"' % VERSION, script.read_text(encoding="utf-8"))
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(VERSION, changelog)

    def test_skill_frontmatter(self):
        text = (ROOT / "skills/job-search-workbench/SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        self.assertIn("name: job-search-workbench", text)
        self.assertIn("description:", text)

    def test_gitignore_covers_private_data(self):
        text = (ROOT / ".gitignore").read_text(encoding="utf-8")
        for entry in ("job-search-data/", "*.xlsx", "*.csv", ".env", "registry.md",
                      "profile.md", "__pycache__/", "backups/"):
            self.assertIn(entry, text, entry)

    def test_no_tracked_user_data(self):
        for path in ROOT.rglob("*"):
            if ".git" in path.parts or not path.is_file():
                continue
            self.assertNotIn("job-search-data", path.parts, str(path))

    def test_privacy_scan_passes(self):
        import privacy_scan
        findings = privacy_scan.scan(ROOT)
        self.assertEqual(findings, [], findings[:10])

    def test_license_is_mit(self):
        text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("MIT License", text)

    def test_chat_and_skill_share_rules(self):
        chat = (ROOT / "CHAT.md").read_text(encoding="utf-8")
        skill = (ROOT / "skills/job-search-workbench/SKILL.md").read_text(encoding="utf-8")
        for phrase in ("E0", "E1", "E2", "A 高度匹配", "不自动投递"):
            self.assertIn(phrase, chat)
            self.assertIn(phrase.replace("A 高度匹配", "A 高度匹配"), skill)

    def test_no_personal_placeholders(self):
        text = (ROOT / "skills/job-search-workbench/references/fields.md").read_text(encoding="utf-8")
        self.assertIn("\u793a\u4f8b\u5e02", text)  # fictional example city
        self.assertNotIn("\u6df1\u5733", text)


if __name__ == "__main__":
    unittest.main()

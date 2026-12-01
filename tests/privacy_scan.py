"""Privacy / credential scanner for the public repository.

Usage:  python tests/privacy_scan.py [--root DIR]
Exits 1 when a rule matches a tracked source file. Never prints full secrets.
"""
import argparse
import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules", ".venv", "venv"}
SKIP_SUFFIX = {".pyc", ".pyo", ".zip", ".xlsx", ".png", ".jpg", ".jpeg", ".gif", ".pdf"}

RULES = [
    ("personal-agent-brand", "\u4f0a\u838e|\u0059isha|\u0079isha"),
    ("legacy-personal-project", "\u0068ardware-job-search"),
    ("real-city-example", "\u6df1\u5733"),
    ("absolute-user-path", r"[A-Za-z]:\\+Users\\+[^\\\s]+|/home/[A-Za-z0-9_-]+/"),
    ("email-address", r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}"),
    ("cn-mobile-number", r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    ("github-token", r"gh[pousr]_[A-Za-z0-9]{20,}"),
    ("openai-style-key", r"sk-[A-Za-z0-9_-]{20,}"),
    ("aws-access-key", r"AKIA[0-9A-Z]{16}"),
    ("private-key-block", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("assigned-secret", r"(?i)(password|passwd|api[_-]?key|secret|token)\s*[:=]\s*['\"][^'\"\s]{8,}['\"]"),
]
COMPILED = [(name, re.compile(pattern)) for name, pattern in RULES]


def iter_files(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.suffix.lower() in SKIP_SUFFIX:
                continue
            yield path


def scan(root):
    findings = []
    for path in iter_files(root):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            findings.append((str(path), 0, "unreadable", str(exc)))
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            for rule, pattern in COMPILED:
                match = pattern.search(line)
                if match:
                    snippet = match.group(0)
                    if len(snippet) > 12:
                        snippet = snippet[:6] + "..." + snippet[-4:]
                    findings.append((str(path), lineno, rule, snippet))
    return findings


def main(argv=None):
    parser = argparse.ArgumentParser(description="Scan repository for private data and credentials")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    findings = scan(root)
    rel = lambda p: str(Path(p).resolve().relative_to(root)) if str(p).startswith(str(root)) else p
    if findings:
        for path, lineno, rule, snippet in findings:
            print("%s:%s: [%s] %s" % (rel(path), lineno, rule, snippet))
        print("FAILED: %d finding(s)" % len(findings))
        return 1
    print("OK: no private data or credentials matched in %s" % root)
    return 0


if __name__ == "__main__":
    sys.exit(main())

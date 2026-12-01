"""Build release artefacts from committed Git blobs (deterministic, LF-only).

Usage:
    python tools/build_release.py --out dist [--rev HEAD]

Outputs:
    <out>/ai-job-search-workbench-<version>-source.zip
    <out>/job-search-workbench-<version>-skill.zip
    <out>/AI-Job-Search-Workbench-<version>-Chat-Instructions.md

Every member of the Skill ZIP is written from `git show <rev>:<path>`, so it is
byte-identical to the same file in the source ZIP. The script verifies this
before exiting and prints a JSON manifest with SHA256 values.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = "skills/job-search-workbench"
SKILL_PREFIX = "job-search-workbench/"


def git(*args):
    proc = subprocess.run(["git", "-C", str(ROOT)] + list(args),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        raise SystemExit("git %s failed: %s" % (" ".join(args), proc.stderr.decode("utf-8", "replace")))
    return proc.stdout


def current_version(rev):
    text = git("show", "%s:%s/scripts/export_views.py" % (rev, SKILL_DIR)).decode("utf-8")
    match = re.search(r'^VERSION = "([^"]+)"', text, re.M)
    if not match:
        raise SystemExit("VERSION not found in export_views.py")
    return match.group(1)


def skill_paths(rev):
    raw = git("ls-tree", "-r", "--name-only", rev, "--", SKILL_DIR).decode("utf-8")
    return sorted(line.strip() for line in raw.splitlines() if line.strip())


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def repo_paths(rev):
    raw = git("ls-tree", "-r", "--name-only", rev).decode("utf-8")
    return sorted(line.strip() for line in raw.splitlines() if line.strip())


def build(rev, outdir):
    version = current_version(rev)
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    source_zip = outdir / ("ai-job-search-workbench-%s-source.zip" % version)
    skill_zip = outdir / ("job-search-workbench-%s-skill.zip" % version)
    chat_md = outdir / ("AI-Job-Search-Workbench-%s-Chat-Instructions.md" % version)

    front = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", rev + "^{commit}"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if front.returncode != 0:
        raise SystemExit("invalid revision: " + rev)
    commit = front.stdout.decode().strip()

    # Both archives are written from raw Git blobs, so local autocrlf/eol
    # settings and git-archive conversion can never change a byte.
    source_blobs = {}
    with zipfile.ZipFile(source_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in repo_paths(commit):
            data = git("show", "%s:%s" % (commit, path))
            arcname = "ai-job-search-workbench/" + path
            zf.writestr(arcname, data)
            source_blobs[arcname] = data

    blobs = {}
    with zipfile.ZipFile(skill_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in skill_paths(commit):
            data = git("show", "%s:%s" % (commit, path))
            arcname = SKILL_PREFIX + path[len(SKILL_DIR) + 1:]
            zf.writestr(arcname, data)
            blobs[arcname] = data

    chat = git("show", "%s:CHAT.md" % commit)
    chat_md.write_bytes(chat)

    mismatches = []
    with zipfile.ZipFile(skill_zip) as zf:
        for arcname, data in blobs.items():
            if zf.read(arcname) != data:
                mismatches.append(arcname)
        if zf.testzip() is not None:
            mismatches.append("zip-integrity")
    if mismatches:
        raise SystemExit("artefact mismatch: " + ", ".join(mismatches))

    with zipfile.ZipFile(source_zip) as zf:
        source_members = {n: zf.read(n) for n in zf.namelist() if not n.endswith("/")}
    for arcname, data in blobs.items():
        source_name = "ai-job-search-workbench/" + SKILL_DIR + "/" + arcname[len(SKILL_PREFIX):]
        if source_members.get(source_name) != data:
            mismatches.append(source_name)
    if mismatches:
        raise SystemExit("source/skill ZIP mismatch: " + ", ".join(mismatches))

    manifest = {
        "version": version,
        "commit": commit,
        "artifacts": [
            {"file": str(source_zip), "size": source_zip.stat().st_size,
             "sha256": sha256_bytes(source_zip.read_bytes())},
            {"file": str(skill_zip), "size": skill_zip.stat().st_size,
             "sha256": sha256_bytes(skill_zip.read_bytes())},
            {"file": str(chat_md), "size": chat_md.stat().st_size,
             "sha256": sha256_bytes(chat_md.read_bytes())},
        ],
        "skill_files": {name: sha256_bytes(data) for name, data in sorted(blobs.items())},
        "byte_identical": True,
    }
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="dist")
    parser.add_argument("--rev", default="HEAD")
    args = parser.parse_args(argv)
    manifest = build(args.rev, args.out)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

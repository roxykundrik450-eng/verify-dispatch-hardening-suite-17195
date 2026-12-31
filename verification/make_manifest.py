"""Rebuild or verify verification/SHA256SUMS over every package file.

Pure standard library: no version-control binary is needed, so this
runs inside the minimal Python verification image as well as in a
plain checkout. Run with --check to verify instead of rewriting, or
--out-dir DIR to write the manifest into DIR without touching the
recorded copy in the tree.
"""

import hashlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST_REL = "verification/SHA256SUMS"
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv"}


def package_files():
    rels = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        if SKIP_DIRS.intersection(path.relative_to(ROOT).parts):
            continue
        if path.suffix == ".pyc":
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel == MANIFEST_REL:
            continue
        rels.append(rel)
    return rels


def _digest(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def rebuild(out_dir=None):
    entries = ["%s  %s" % (_digest(rel), rel) for rel in package_files()]
    if out_dir is None:
        target = ROOT / MANIFEST_REL
    else:
        target = pathlib.Path(out_dir) / "SHA256SUMS"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(entries) + "\n", encoding="utf-8")
    return len(entries)


def verify():
    """Return (ok_count, problems) for the recorded manifest."""
    manifest = ROOT / MANIFEST_REL
    if not manifest.is_file():
        return 0, ["missing %s" % MANIFEST_REL]
    ok = 0
    problems = []
    seen = set()
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, sep, rel = line.partition("  ")
        if not sep or not rel:
            problems.append("malformed manifest line: %r" % line[:80])
            continue
        seen.add(rel)
        if not (ROOT / rel).is_file():
            problems.append("manifest lists missing file: %s" % rel)
        elif _digest(rel) != digest:
            problems.append("checksum mismatch: %s" % rel)
        else:
            ok += 1
    for rel in package_files():
        if rel not in seen:
            problems.append("file not covered by manifest: %s" % rel)
    return ok, problems


if __name__ == "__main__":
    if "--check" in sys.argv[1:]:
        ok_count, manifest_problems = verify()
        for problem in manifest_problems:
            print("FAIL: " + problem)
        print("sha256 manifest: %d files OK" % ok_count)
        raise SystemExit(1 if manifest_problems else 0)
    out_dir = None
    if "--out-dir" in sys.argv[1:]:
        index = sys.argv.index("--out-dir")
        if index + 1 >= len(sys.argv):
            print("usage: make_manifest.py [--check] [--out-dir DIR]",
                  file=sys.stderr)
            raise SystemExit(2)
        out_dir = sys.argv[index + 1]
    print("manifest entries: %d" % rebuild(out_dir))

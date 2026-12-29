"""Rebuild verification/SHA256SUMS over every tracked package file."""

import hashlib
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST_REL = "verification/SHA256SUMS"


def package_files():
    if (ROOT / ".git").is_dir():
        result = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others",
             "--exclude-standard"],
            cwd=ROOT, capture_output=True)
        if result.returncode == 0:
            rels = sorted(p.decode("utf-8", errors="replace")
                          for p in result.stdout.split(b"\x00") if p)
            return [rel for rel in rels
                    if rel != MANIFEST_REL and (ROOT / rel).is_file()]
    rels = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel == MANIFEST_REL or rel.startswith(".git/"):
            continue
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        rels.append(rel)
    return rels


def rebuild():
    entries = []
    for rel in package_files():
        digest = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
        entries.append("%s  %s" % (digest, rel))
    target = ROOT / MANIFEST_REL
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(entries) + "\n", encoding="utf-8")
    return len(entries)


if __name__ == "__main__":
    print("manifest entries: %d" % rebuild())

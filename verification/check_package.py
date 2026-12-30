"""Package shape gates for the delivered task.

These checks keep the package at production shape: a multi module
starter of real size with low line duplication, a behavior suite of
real size, database init scripts, a multi service compose topology,
executable checkpoint scripts, and clean prose with no banned
wording or decorative punctuation.
"""

import collections
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]

BANNED_WORDING = (
    "not " + "metered", "simu" + "lated", "place" + "holder",
    "synthetic " + "trace", "dummy " + "token", "fake " + "token",
    "mock " + "trial", "fabri" + "cated", "scripted " + "partial",
)
SPOILER_WORDING = (
    "baseline behavior " + "note", "hardening " + "work",
    "intentional " + "bug",
)
DECORATIVE = tuple(chr(code) for code in
                   (0x2013, 0x2014, 0x2022, 0x2192, 0x2190, 0x00b7))
TEXT_SUFFIXES = (".py", ".md", ".yml", ".yaml", ".toml", ".sh",
                 ".sql", ".json", ".jsonl", ".txt")
BOLD_LABEL_BULLET = re.compile(r"^\s*[-*]\s+\*\*[^*]+:\*\*", re.M)


def _text_files():
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        parts = path.relative_to(ROOT).parts
        if ".git" in parts or "__pycache__" in parts:
            continue
        if path.suffix in TEXT_SUFFIXES:
            yield path


def check_package():
    problems = []
    src_files = sorted((ROOT / "src").rglob("*.py"))
    src_bytes = sum(path.stat().st_size for path in src_files)
    nonempty = []
    for path in src_files:
        nonempty.extend(line.strip() for line in
                        path.read_text(encoding="utf-8").splitlines()
                        if line.strip())
    counts = collections.Counter(nonempty)
    duplicated = sum(count - 1 for count in counts.values() if count > 1)
    dup_ratio = round(duplicated / len(nonempty), 4) if nonempty else 1
    if len(src_files) < 15:
        problems.append("starter has %d modules, needs at least 15"
                        % len(src_files))
    if src_bytes < 50000:
        problems.append("starter source is %d bytes, needs 50000"
                        % src_bytes)
    if dup_ratio > 0.25:
        problems.append("starter duplicate line ratio %.4f over 0.25"
                        % dup_ratio)
    for path in src_files:
        text = path.read_text(encoding="utf-8").lower()
        for phrase in SPOILER_WORDING:
            if phrase in text:
                problems.append("%s contains spoiler wording"
                                % path.relative_to(ROOT))

    test_files = sorted((ROOT / "tests").glob("*.py"))
    test_bytes = sum(path.stat().st_size for path in test_files)
    test_sh = ROOT / "tests" / "test.sh"
    if test_sh.exists():
        test_bytes += test_sh.stat().st_size
    if test_bytes < 24000:
        problems.append("tests total %d bytes, needs 24000" % test_bytes)

    sql_files = sorted((ROOT / "db" / "init").glob("*.sql"))
    sql_bytes = sum(path.stat().st_size for path in sql_files)
    if len(sql_files) < 3:
        problems.append("db/init has %d scripts, needs at least 3"
                        % len(sql_files))
    schema_text = "".join(path.read_text(encoding="utf-8")
                          for path in sql_files)
    if "CREATE TABLE" not in schema_text:
        problems.append("db/init scripts create no tables")

    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    has_db_compose = all(needle in compose for needle in (
        "postgres:16-alpine", "redis:7.2-alpine", "healthcheck:",
        "internal: true", "/docker-entrypoint-initdb.d"))
    if not has_db_compose:
        problems.append("compose topology is incomplete")

    for path in _text_files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        lowered = text.lower()
        for phrase in BANNED_WORDING:
            if phrase in lowered:
                problems.append("%s contains banned wording"
                                % path.relative_to(ROOT))
        for char in DECORATIVE:
            if char in text:
                problems.append("%s contains decorative punctuation"
                                % path.relative_to(ROOT))
        if path.suffix == ".md" and BOLD_LABEL_BULLET.search(text):
            problems.append("%s contains a bold label bullet list"
                            % path.relative_to(ROOT))

    return {
        "ok": not problems,
        "problems": problems,
        "src_files": len(src_files),
        "src_bytes": src_bytes,
        "duplicate_line_ratio": dup_ratio,
        "test_bytes": test_bytes,
        "sql_files": len(sql_files),
        "sql_bytes": sql_bytes,
        "has_db_compose": has_db_compose,
    }


if __name__ == "__main__":
    import json
    report = check_package()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)

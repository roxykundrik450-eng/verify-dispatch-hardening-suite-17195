"""Apply a unified diff using only the Python standard library.

The solve and verification environments run in a minimal Python image
with no version-control or patching binaries installed, so this module
implements the small, strict subset of unified-diff application the
package needs: file creation, deletion and modification with exact
context verification. Every hunk is validated against the target file
before anything is written, and a mismatch aborts the whole patch.
"""

import pathlib
import re
import sys

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
NO_NEWLINE = "\\ No newline at end of file"


class PatchError(RuntimeError):
    pass


def _strip_prefix(raw):
    raw = raw.strip()
    if raw == "/dev/null":
        return None
    # Drop the conventional a/ or b/ prefix (one path component).
    parts = raw.split("/", 1)
    rel = parts[1] if len(parts) == 2 else raw
    path = pathlib.PurePosixPath(rel)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise PatchError("unsafe path in patch: %r" % raw)
    return path.as_posix()


def _parse(text):
    """Parse unified diff text into per-file sections with hunks."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    sections = []
    section = None
    hunk = None
    for line in lines:
        if line.startswith("diff --git "):
            section = {"old": None, "new": None, "hunks": []}
            sections.append(section)
            hunk = None
            continue
        if section is None:
            if line.startswith("--- ") or line.startswith("@@ "):
                section = {"old": None, "new": None, "hunks": []}
                sections.append(section)
            else:
                continue
        if line.startswith("Binary files") or line.startswith("GIT binary"):
            raise PatchError("binary patches are not supported")
        if line.startswith("rename from") or line.startswith("rename to"):
            raise PatchError("rename patches are not supported")
        if line.startswith("--- "):
            section["old"] = _strip_prefix(line[4:].split("\t")[0])
            hunk = None
            continue
        if line.startswith("+++ "):
            section["new"] = _strip_prefix(line[4:].split("\t")[0])
            hunk = None
            continue
        match = HUNK_RE.match(line)
        if match:
            old_start = int(match.group(1))
            old_count = int(match.group(2)) if match.group(2) is not None else 1
            new_start = int(match.group(3))
            new_count = int(match.group(4)) if match.group(4) is not None else 1
            hunk = {"old_start": old_start, "old_count": old_count,
                    "new_start": new_start, "new_count": new_count,
                    "entries": []}
            section["hunks"].append(hunk)
            continue
        if hunk is not None:
            if line == NO_NEWLINE:
                if not hunk["entries"]:
                    raise PatchError("misplaced no-newline marker")
                kind, body, _ = hunk["entries"][-1]
                hunk["entries"][-1] = (kind, body, True)
                continue
            if line == "":
                # A bare empty line is a context line with empty body in
                # some diff producers; treat it as such.
                hunk["entries"].append((" ", "", False))
                continue
            kind = line[0]
            if kind not in (" ", "+", "-"):
                raise PatchError("unexpected patch line: %r" % line[:80])
            hunk["entries"].append((kind, line[1:], False))
            continue
        # Index/mode/header lines between sections are ignored.
    if not sections:
        raise PatchError("no file sections found in patch")
    for section in sections:
        if section["old"] is None and section["new"] is None:
            raise PatchError("patch section without file paths")
        if not section["hunks"]:
            raise PatchError("patch section without hunks for %s"
                             % (section["new"] or section["old"]))
    return sections


def _split_content(text):
    if text == "":
        return [], True
    final_newline = text.endswith("\n")
    lines = text.split("\n")
    if final_newline:
        lines.pop()
    return lines, final_newline


def _apply_section(root, section):
    """Return (rel_path, new_text_or_None_for_delete)."""
    old_rel = section["old"]
    new_rel = section["new"]
    if old_rel is not None and new_rel is not None and old_rel != new_rel:
        raise PatchError("path change %s -> %s is not supported"
                         % (old_rel, new_rel))
    rel = new_rel if new_rel is not None else old_rel
    target = root / rel
    if old_rel is None:
        if target.exists():
            raise PatchError("cannot create existing file: %s" % rel)
        old_lines, final_newline = [], True
    else:
        if not target.is_file():
            raise PatchError("cannot patch missing file: %s" % rel)
        old_lines, final_newline = _split_content(
            target.read_text(encoding="utf-8"))

    result = list(old_lines)
    offset = 0
    for hunk in section["hunks"]:
        entries = hunk["entries"]
        old_side = [body for kind, body, _ in entries if kind in (" ", "-")]
        new_side = [(body, no_nl) for kind, body, no_nl in entries
                    if kind in (" ", "+")]
        if len(old_side) != hunk["old_count"]:
            raise PatchError(
                "%s: hunk header says %d old lines, body has %d"
                % (rel, hunk["old_count"], len(old_side)))
        if len(new_side) != hunk["new_count"]:
            raise PatchError(
                "%s: hunk header says %d new lines, body has %d"
                % (rel, hunk["new_count"], len(new_side)))
        if hunk["old_count"] == 0:
            start = hunk["old_start"] + offset
        else:
            start = hunk["old_start"] - 1 + offset
        if start < 0 or start + len(old_side) > len(result):
            raise PatchError("%s: hunk at line %d is out of range"
                             % (rel, hunk["old_start"]))
        actual = result[start:start + len(old_side)]
        if actual != old_side:
            raise PatchError(
                "%s: context mismatch at line %d (expected %r, found %r)"
                % (rel, hunk["old_start"],
                   old_side[:2], actual[:2]))
        touches_end = start + len(old_side) == len(result)
        result[start:start + len(old_side)] = [body for body, _ in new_side]
        if touches_end:
            if new_side:
                final_newline = not new_side[-1][1]
            else:
                final_newline = True
        offset += len(new_side) - len(old_side)

    if new_rel is None:
        if result:
            raise PatchError("%s: deletion patch leaves content behind" % rel)
        return rel, None
    text = "\n".join(result)
    if result and final_newline:
        text += "\n"
    return rel, text


def apply_patch(root, patch_path, check=False):
    """Apply the patch at patch_path under root. Returns changed paths.

    All sections are validated and computed before any file is written,
    so a failing patch leaves the tree untouched.
    """
    root = pathlib.Path(root)
    patch_path = pathlib.Path(patch_path)
    if not patch_path.is_absolute():
        patch_path = root / patch_path
    sections = _parse(patch_path.read_text(encoding="utf-8"))
    planned = [_apply_section(root, section) for section in sections]
    if check:
        return [rel for rel, _ in planned]
    for rel, text in planned:
        target = root / rel
        if text is None:
            target.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
    return [rel for rel, _ in planned]


def main(argv):
    args = [a for a in argv if a != "--check"]
    check = "--check" in argv
    if len(args) != 2:
        print("usage: apply_patch.py [--check] PATCH ROOT", file=sys.stderr)
        return 2
    try:
        changed = apply_patch(args[1], args[0], check=check)
    except (PatchError, OSError) as exc:
        print("apply_patch: %s" % exc, file=sys.stderr)
        return 1
    verb = "checked" if check else "applied"
    print("%s %s (%s)" % (verb, args[0], ", ".join(changed)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

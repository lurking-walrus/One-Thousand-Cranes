#!/usr/bin/env python3
"""Checks a Unity project's files without opening it in the editor.

Run from the repository root. It reads every file git tracks and checks that:

1. No text file holds a merge-conflict marker.
2. ProjectSettings/ProjectVersion.txt names an editor version.
3. Every .meta file parses as YAML, has fileFormatVersion and a 32-character
   hex guid, and no two .meta files share a guid (a duplicate guid silently
   breaks references in the editor).
4. Every .meta file that describes a file sits next to that file. A folder's
   .meta may stand alone, because git does not track empty folders.

The C# scripts are parsed separately, by CSharpSyntax (see the CI workflow).
Prints each problem and exits non-zero when any check fails.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import PurePosixPath

import yaml

CONFLICT_MARKER = re.compile(rb"^(<<<<<<< |>>>>>>> |=======\r?$)", re.MULTILINE)
GUID = re.compile(r"^[0-9a-f]{32}$")
EDITOR_VERSION = re.compile(r"^m_EditorVersion: \d+\.\d+\.\d+", re.MULTILINE)


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], check=True, capture_output=True
    ).stdout
    return [path for path in out.decode("utf-8").split("\0") if path]


def main() -> int:
    files = tracked_files()
    problems: list[str] = []

    # Every path in the tree, including the folders that hold the files.
    present: set[str] = set(files)
    for path in files:
        for parent in PurePosixPath(path).parents:
            if str(parent) != ".":
                present.add(str(parent))

    # 1. Merge-conflict markers, in files with no NUL byte near the start.
    for path in files:
        with open(path, "rb") as handle:
            data = handle.read()
        if b"\0" not in data[:8192] and CONFLICT_MARKER.search(data):
            problems.append(f"{path}: merge-conflict marker")

    # 2. Editor version.
    try:
        with open("ProjectSettings/ProjectVersion.txt", encoding="utf-8") as handle:
            if not EDITOR_VERSION.search(handle.read()):
                problems.append(
                    "ProjectSettings/ProjectVersion.txt: no m_EditorVersion"
                )
    except FileNotFoundError:
        problems.append("ProjectSettings/ProjectVersion.txt: missing")

    # 3 and 4. .meta files.
    guids: dict[str, str] = {}
    metas = [path for path in files if path.endswith(".meta")]
    for path in metas:
        try:
            with open(path, encoding="utf-8") as handle:
                doc = yaml.safe_load(handle)
        except (yaml.YAMLError, UnicodeDecodeError) as error:
            problems.append(f"{path}: does not parse: {' '.join(str(error).split())}")
            continue
        if not isinstance(doc, dict) or "fileFormatVersion" not in doc:
            problems.append(f"{path}: no fileFormatVersion")
            continue
        guid = str(doc.get("guid", ""))
        if not GUID.match(guid):
            problems.append(f"{path}: guid {guid!r} is not 32 hex characters")
        elif guid in guids:
            problems.append(f"{path}: guid {guid} is also used by {guids[guid]}")
        else:
            guids[guid] = path
        asset = path[: -len(".meta")]
        if doc.get("folderAsset") not in (True, "yes") and asset not in present:
            problems.append(f"{path}: no file named {asset}")

    for problem in problems:
        print(f"::error::{problem}")
    print(
        f"Checked {len(files)} files, {len(metas)} of them .meta files: {len(problems)} problem(s)."
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

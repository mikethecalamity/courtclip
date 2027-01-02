#!/usr/bin/env python
"""Every file a doc points to has to exist: `docs/spec/detection.md`, `tools/check_docs.py`.

Usage: python tools/check_docs.py
"""
import posixpath
import re
import subprocess
import sys

ROOT = re.compile(r"^(courtclips|docs|tools|tests|\.claude)/")
IS_DOC = re.compile(r"^[\w./-]+\.md$")


def missing(doc, text, known):
    """The paths `text` names in backticks that aren't in `known`, as (line number, path)."""
    found = []
    for number, line in enumerate(text.split("\n"), 1):
        for path in re.findall(r"`([^`\s]+)`", line):
            name = re.sub(r":\d+(-\d+)?$", "", path).rstrip("/")
            # Only what's surely a path: from the root, or a doc's name. Not patterns
            if not (ROOT.match(name) or IS_DOC.match(name)) or re.search(r"[*<>{}…]", name):
                continue
            beside = posixpath.normpath(posixpath.join(posixpath.dirname(doc), name))
            if not {name, beside, f"docs/{name}", f"docs/spec/{name}"} & known:
                found.append((number, path))
    return found


def main():
    def git(*args):
        return subprocess.run(["git", "ls-files", "-z", *args], capture_output=True, text=True, check=True).stdout.split("\0")

    files = [f for f in git() + git("-o", "--exclude-standard") if f and posixpath.exists(f)]
    known = set(files)
    for f in files:
        while f := posixpath.dirname(f):
            known.add(f)
    bad = 0
    for doc in (f for f in files if f.endswith(".md")):
        with open(doc, encoding="utf-8") as fh:
            for number, path in missing(doc, fh.read(), known):
                print(f"{doc}:{number}  no such file: {path}", file=sys.stderr)
                bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Keep research notes and Discord message links out of this public repository.

Research, scouts and agent briefs were published here by default. They now stay
on disk, ignored by Git. An ignored file can still be added with `git add -f`,
and a note added in one commit and deleted in the next is still published, so
this reads the tracked files and every commit not yet on origin/main.

Exit 0 when clean, 1 with every offender listed otherwise.
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRIVATE = (".planning/research/", ".gsd/tmp/", ".local/")
# Shipped code and skills cite these two as their written contract.
ALLOWED = {
    ".planning/research/2026-08-24-item-writing-standards.md",
    ".planning/research/phase-16/14-synthesis.md",
}
MESSAGE_LINK = r"discord(app)?\.com/channels/[0-9]+/[0-9]+"
MAIN = "origin/main"


def git(*args, ok=(0,)):
    proc = subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    if proc.returncode not in ok:
        raise RuntimeError(proc.stderr.strip() or "git %s failed" % args[0])
    return proc.stdout


def is_private(name):
    return name.startswith(PRIVATE) and name not in ALLOWED


def links(commit=None):
    # git grep exits 1 when nothing matches, which is the passing case.
    where = [MESSAGE_LINK, commit] if commit else ["--cached", MESSAGE_LINK]
    return git("grep", "-lIzE", *where, ok=(0, 1)).split("\0")


def main():
    problems = set()
    for name in git("ls-files", "-z").split("\0"):
        if is_private(name):
            problems.add("%s: research and briefs stay local" % name)
    for name in filter(None, links()):
        problems.add("%s: links to a Discord message" % name)

    if git("rev-parse", "--verify", "--quiet", MAIN, ok=(0, 1)).strip():
        for commit in git("rev-list", "HEAD", "^" + MAIN).split():
            added = git("show", "--format=", "--name-only", "-z", "-m",
                        "--diff-filter=AMR", commit).split("\0")
            for name in added:
                if is_private(name.strip()):
                    problems.add("%s %s: research and briefs stay local"
                                 % (commit[:8], name.strip()))
            for hit in filter(None, links(commit)):
                problems.add("%s %s: links to a Discord message"
                             % (commit[:8], re.sub(r"^[0-9a-f]+:", "", hit)))

    if problems:
        print("private notes check failed:\n  " + "\n  ".join(sorted(problems)))
        return 1
    print("private notes: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())

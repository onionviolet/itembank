#!/usr/bin/env python3
"""preflight_roundtrip: the local gate mirror cannot drift from CI.

`scripts/preflight.py` exists so a change can be checked before it is pushed.
A mirror maintained by hand rots, and this repo already paid for that once:
the CI test-suite step used to name its test files explicitly and two files
existed that CI never ran. The fix there was to stop hand-listing. The fix
here is the same move applied to the mirror: every step name in
`.github/workflows/ci.yml` must be claimed by a preflight gate or listed in
`CI_ONLY` with a reason, and the broken-fixture message list must be
identical in both places.

Standard library only. Run directly: python tests/preflight_roundtrip.py
"""
import os
import contextlib
import io
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import preflight  # noqa: E402

CI = os.path.join(ROOT, ".github", "workflows", "ci.yml")

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)


ci_text = open(CI, encoding="utf-8").read()

# Step names, not `uses:` entries: `- name:` lines nested under steps.
ci_steps = re.findall(r"^      - name: (.+)$", ci_text, re.M)
check(len(ci_steps) >= 10, "parsed only %d CI steps; the regex has drifted "
      "from the workflow's indentation" % len(ci_steps))

claimed = {step for _, step, _, _ in preflight.GATES} | set(preflight.CI_ONLY)

unmirrored = [s for s in ci_steps if s not in claimed]
check(not unmirrored,
      "CI steps that no preflight gate claims and CI_ONLY does not excuse: %s"
      % ", ".join(unmirrored))

stale = [s for s in claimed if s not in ci_steps and s not in preflight.LOCAL_ONLY]
check(not stale,
      "preflight names steps that CI no longer has: %s" % ", ".join(stale))

# Every CI_ONLY entry carries a real reason, so "not mirrored" never becomes a
# silent dumping ground.
for step, why in preflight.CI_ONLY.items():
    check(len(why.strip()) > 30,
          "CI_ONLY[%r] needs a reason, not a placeholder" % step)

# The broken-fixture message list is duplicated by necessity (CI is shell, the
# mirror is Python). Duplication is fine; divergence is not.
# Read the `for msg in "..." "..."; do` list only. A plain quoted-string scan
# over the whole step also swallows the two echo lines, which are prose, not
# linter contract.
loop = re.search(r"for msg in\s+(.*?);\s*do",
                 ci_text.split("Broken fixture is caught")[1].split("- name:")[0],
                 re.S)
check(loop is not None, "the broken-fixture step no longer has a `for msg in` list")
ci_messages = re.findall(r'"([^"]+)"', loop.group(1)) if loop else []
check(sorted(ci_messages) == sorted(preflight.BROKEN_MESSAGES),
      "BROKEN_MESSAGES disagrees with CI.\n  CI:        %s\n  preflight: %s"
      % (sorted(ci_messages), sorted(preflight.BROKEN_MESSAGES)))

# Gate ids are unique and usable on a command line.
ids = [g[0] for g in preflight.GATES]
check(len(ids) == len(set(ids)), "duplicate preflight gate id: %s" % ids)

check(any(g[0] == "layers" and not g[3] for g in preflight.GATES),
      "core-layer gate is missing or skipped by --quick")
check(set(preflight.LOCAL_ONLY) <= claimed, "local gate declarations are stale")

# Existing local work is allowed, but the Python suite may not change it.
if shutil.which("git") is not None:
    with tempfile.TemporaryDirectory() as root, mock.patch.object(preflight, "ROOT", root):
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        tracked, untracked = Path(root) / "draft.txt", Path(root) / "notes.txt"
        tracked.write_bytes(b"index\n")
        subprocess.run(["git", "-c", "core.autocrlf=false", "add", "draft.txt"],
                       cwd=root, check=True)
        tracked.write_bytes(b"existing local draft\n")
        untracked.write_bytes(b"existing notes\n")
        before = preflight.tree_snapshot()
        ok, _ = preflight.gate_clean_tree(before)
        check(ok, "pre-existing staged and unstaged work failed the suite-write check")

        tracked.write_bytes(b"a test overwrote the dirty file\n")
        check(preflight.tree_snapshot()[0] == before[0],
              "changed tracked fixture no longer exercises an unchanged Git status")
        ok, _ = preflight.gate_clean_tree(before)
        check(not ok, "suite-write check missed an overwrite of an already dirty tracked file")
        tracked.write_bytes(b"existing local draft\n")

        untracked.write_bytes(b"a test overwrote the existing notes\n")
        ok, _ = preflight.gate_clean_tree(before)
        check(not ok, "suite-write check missed an overwrite of an untracked file")
        untracked.write_bytes(b"existing notes\n")

        (Path(root) / "stray-output.txt").write_bytes(b"new test output\n")
        ok, _ = preflight.gate_clean_tree(before)
        check(not ok, "suite-write check missed a newly created untracked file")

        def run_synthetic_suite():
            tracked.write_bytes(b"changed by the Python suite\n")
            return True, ""

        gates = [("tests", "Synthetic Python suite", run_synthetic_suite, True),
                 ("clean", "Synthetic suite-write check", preflight.gate_clean_tree, True)]
        output = io.StringIO()
        with mock.patch.object(preflight, "GATES", gates), \
                mock.patch.object(sys, "argv", ["preflight.py"]), contextlib.redirect_stdout(output):
            status = preflight.main()
        check(status == 1 and "FAIL    clean" in output.getvalue(),
              "preflight did not take its snapshot before launching the Python suite")

# Static imports include nested and multiline statements. Strings, comments,
# similarly named packages, and non-root clients must not trigger the gate.
with tempfile.TemporaryDirectory() as root:
    for name in ("build.py", "itembank.py", "server.py"):
        with open(os.path.join(root, name), "w", encoding="utf-8") as source:
            source.write("import surfaces\n")
    os.mkdir(os.path.join(root, "surfaces"))
    with open(os.path.join(root, "surfaces", "client.py"), "w", encoding="utf-8") as source:
        source.write("import surfaces\n")
    core = os.path.join(root, "new_core.py")
    with mock.patch.object(preflight, "ROOT", root):
        with open(core, "w", encoding="utf-8") as source:
            source.write('# import surfaces\ntext = "from surfaces import lesson"\n'
                         'import surfaces_extra\n')
        ok, _ = preflight.gate_core_layers()
        check(ok, "core-layer gate rejected non-import text or excluded files")
        with open(core, "w", encoding="utf-8") as source:
            source.write('import os, surfaces.lesson as reader\n'
                         'def nested():\n    from surfaces import (\n        settings,\n    )\n'
                         '    import surfaces\n    from surfaces.lesson import reader\n')
        ok, message = preflight.gate_core_layers()
        check(not ok and all('new_core.py:%d:' % line in message for line in (1, 3, 6, 7)),
              "core-layer gate missed static or function-local imports: " + message)
        with open(core, "w", encoding="utf-8") as source:
            source.write('invalid Python syntax !\n')
        ok, _ = preflight.gate_core_layers()
        check(not ok, "core-layer gate silently skipped an unparseable module")

# Size warnings cover tracked root and nested surface modules, preserve the
# strict threshold, sort descending, and never fail the command.
check(any(g[0] == "size" and not g[3] for g in preflight.GATES),
      "module-size warning is missing or skipped by --quick")
with tempfile.TemporaryDirectory() as root:
    inventory = {"large.py": 3001, "surfaces/nested/client.py": 4000,
                 "boundary.py": 3000, "tests/ignored.py": 5000,
                 "scripts/ignored.py": 6000, "untracked.py": 7000}
    for name, count in inventory.items():
        path = os.path.join(root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as source:
            source.write("# line\n" * count)
    tracked = "\0".join(name for name in inventory if name != "untracked.py") + "\0"
    with mock.patch.object(preflight, "ROOT", root), \
            mock.patch.object(preflight, "run", return_value=(0, tracked)):
        ok, message = preflight.gate_module_size()
    check(ok and message.splitlines()[1:] == [
        "surfaces/nested/client.py: 4000 lines", "large.py: 3001 lines"],
        "module-size warning changed threshold, scope, ordering or status: " + message)
    output = io.StringIO()
    with mock.patch.object(preflight, "GATES", [("size", "Python module size warning", lambda: (ok, message), False)]), \
            mock.patch.object(sys, "argv", ["preflight.py", "--quick"]), contextlib.redirect_stdout(output):
        status = preflight.main()
    check(status == 0 and "WARN" in output.getvalue() and
          "large.py: 3001 lines" in output.getvalue(),
          "module-size warning failed preflight or hid a listed module")

# Source-only verification must never launch one of the fresh archive tests,
# while default CI parity still runs the whole inventory.
names = sorted(preflight.APP_BUILD_TESTS) + ["protocol_roundtrip.py"]
with mock.patch.object(preflight.os, "listdir", return_value=names), \
        mock.patch.object(preflight, "run", return_value=(0, "")) as runner, \
        mock.patch("builtins.print"):
    ok, message = preflight.gate_tests(source_only=True)
    check(ok and runner.call_count == 1 and "deferred" in message,
          "source-only tests launched a fresh archive or hid the deferred gate")
    runner.reset_mock()
    preflight.gate_tests()
    check(runner.call_count == len(names), "default preflight omitted an archive test")

with mock.patch.object(preflight.shutil, "which", return_value="available"), \
        mock.patch.object(preflight, "run", return_value=(0, "")) as runner:
    ok, _message = preflight.gate_js_tests(source_only=True)
    check(ok is not False, "installed JS dependency inspection failed")
    check(not any(call.args[0][:2] == ["npm", "ci"] for call in runner.call_args_list),
          "source-only JS gate installed dependencies")

# Passing cases and long early failures must not hide a later failed test.
for gate_id in ("tests", "js"):
    diagnostics = "passing cases\n" * 30 + "== tests/later.py\nlate failure traceback"
    output = io.StringIO()
    with mock.patch.object(preflight, "GATES", [(gate_id, "Synthetic suite", lambda: (False, diagnostics), False)]), \
            mock.patch.object(sys, "argv", ["preflight.py"]), contextlib.redirect_stdout(output):
        status = preflight.main()
    check(status == 1 and "== tests/later.py" in output.getvalue() and "late failure traceback" in output.getvalue(),
          "preflight hid a later %s failure behind truncated diagnostics" % gate_id)

if failures:
    for f in failures:
        print("FAIL " + f)
    sys.exit(1)
print("preflight_roundtrip: ok (%d CI steps, %d gates, %d ci-only)"
      % (len(ci_steps), len(preflight.GATES), len(preflight.CI_ONLY)))

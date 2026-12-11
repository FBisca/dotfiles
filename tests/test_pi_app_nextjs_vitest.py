"""Scoped Kalios tools delegate bounded commands through Pi's normal Bash tool."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from support import ROOT, git, make_repo


EXTENSION = ROOT / "agents/.pi/extensions/app-nextjs-vitest.ts"
PROBE = """
import extension from %s;
const [main, linked, foreign, flutter, flutterWorktree] = process.argv.slice(1);
const good = { files: ["test/one.test.ts", "apps/api/test/two.test.ts"], workers: 3 };
async function probe(cwd, params, blocked = false, trusted = true, name = "app_nextjs_vitest") {
  let start, tool;
  const calls = [];
  const ctx = {
    cwd, isProjectTrusted: () => trusted,
    async executeTool(name, input) {
      calls.push({ name, input });
      return { result: { content: [{ type: "text", text: blocked ? "denied by Bash policy" : "ran" }], details: {} }, isError: blocked };
    },
  };
  extension({ on: (_name, handler) => { start = handler; }, registerTool: t => { if (t.name === name) tool = t; } });
  await start({}, ctx);
  if (!tool) return { available: false, calls };
  try { return { available: true, calls, result: await tool.execute("fixture", params, undefined, undefined, ctx) }; }
  catch { return { available: true, calls, rejected: true }; }
}
console.log(JSON.stringify({
  main: await probe(main, good),
  worktree: await probe(linked + "/apps/api", good, true),
  otherRepo: await probe(foreign, good),
  untrusted: await probe(main, good, false, false),
  rejected: await Promise.all([
    { files: [] }, { files: ["--config=other.ts"] },
    { files: ["test/../other.test.ts"] }, { files: ["test/link.test.ts"] },
    { files: ["test/missing.test.ts"] }, { files: ["test/one.test.ts\\n"] },
    { ...good, workers: 4 }, { ...good, project: "eval" },
  ].map(input => probe(main, input))),
  flutterTest: await probe(flutter, { files: ["test/one_test.dart"] }, false, true, "app_flutter_test"),
  dartFormat: await probe(flutterWorktree, { files: ["lib/widget.dart", "test/one_test.dart"] }, true, true, "app_dart_format"),
  flutterInNext: await probe(main, { files: ["test/one_test.dart"] }, false, true, "app_flutter_test"),
  vitestInFlutter: await probe(flutter, good),
  untrustedFlutter: await probe(flutter, { files: ["test/one_test.dart"] }, false, false, "app_flutter_test"),
  flutterRejected: await Promise.all([
    { files: [] }, { files: ["--update-goldens"] }, { files: ["lib/widget.dart"] },
    { files: ["test/../test/one_test.dart"] }, { files: ["test/link_test.dart"] },
    { files: ["test/missing_test.dart"] }, { files: ["test/one_test.dart\\n"] },
    { files: ["test/one_test.dart"], args: ["--coverage"] },
  ].map(input => probe(flutter, input, false, true, "app_flutter_test"))),
  dartRejected: await Promise.all([
    { files: ["lib/"] }, { files: ["lib/*.dart"] },
    { files: ["test/one_test.dart"], options: ["--output=none"] },
  ].map(input => probe(flutter, input, false, true, "app_dart_format"))),
}));
"""


def node_binary():
    """The real node executable: a version-manager shim (mise) refuses to run under the probe's fake HOME."""
    return subprocess.run([shutil.which("node"), "-p", "process.execPath"],
                          check=True, text=True, capture_output=True).stdout.strip()


@unittest.skipUnless(shutil.which("node"), "Node loads the Pi extension's TypeScript")
class AppNextjsVitestTest(unittest.TestCase):
    def test_scoped_unit_test_tool_uses_the_bash_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            main = make_repo(home / "developer/kalios/app-nextjs")
            foreign = make_repo(home / "foreign/app-nextjs")
            linked = home / "ticket"
            tests = main / "apps/api/test"
            tests.mkdir(parents=True)
            for name in ("one.test.ts", "two.test.ts"):
                (tests / name).write_text("// fixture\n")
            (tests / "link.test.ts").symlink_to(tests / "one.test.ts")
            git("add", "apps", cwd=main)
            git("commit", "-qm", "unit test fixtures", cwd=main)
            git("worktree", "add", "--quiet", "--detach", str(linked), cwd=main)
            flutter = make_repo(home / "developer/kalios/app-flutter")
            flutter_worktree = home / "flutter-ticket"
            (flutter / "pubspec.yaml").write_text("name: fixture\n")
            for path in ("lib/widget.dart", "test/one_test.dart"):
                file = flutter / path
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text("// fixture\n")
            (flutter / "test/link_test.dart").symlink_to(flutter / "test/one_test.dart")
            git("add", ".", cwd=flutter)
            git("commit", "-qm", "Flutter fixtures", cwd=flutter)
            git("worktree", "add", "--quiet", "--detach", str(flutter_worktree), cwd=flutter)
            script = PROBE % json.dumps(EXTENSION.as_uri())
            completed = subprocess.run(
                [node_binary(), "--input-type=module", "-e", script,
                 *map(str, (main, linked, foreign, flutter, flutter_worktree))],
                env={"HOME": str(home)}, check=True, text=True, capture_output=True,
            )
        records = json.loads(completed.stdout)
        self.assertTrue(records["main"]["available"], completed.stderr)
        expected = "./node_modules/.bin/vitest run --project unit --maxWorkers=3 test/one.test.ts test/two.test.ts"
        self.assertEqual(records["main"]["calls"], [
            {"name": "bash", "input": {"command": "cd apps/api && " + expected, "timeout": 600}},
        ])
        self.assertEqual(records["worktree"]["calls"], [
            {"name": "bash", "input": {"command": expected, "timeout": 600}},
        ])
        self.assertTrue(records["worktree"]["result"]["isError"])
        self.assertEqual(records["worktree"]["result"]["content"][0]["text"], "denied by Bash policy")
        self.assertEqual(records["flutterTest"]["calls"], [
            {"name": "bash", "input": {"command": "flutter test test/one_test.dart", "timeout": 600}},
        ])
        self.assertEqual(records["dartFormat"]["calls"], [
            {"name": "bash", "input": {"command": "dart format lib/widget.dart test/one_test.dart", "timeout": 600}},
        ])
        self.assertTrue(records["dartFormat"]["result"]["isError"])
        for name in ("otherRepo", "untrusted", "flutterInNext", "vitestInFlutter", "untrustedFlutter"):
            self.assertEqual(records[name], {"available": False, "calls": []}, name)
        for key in ("rejected", "flutterRejected", "dartRejected"):
            for run in records[key]:
                self.assertEqual(run, {"available": True, "calls": [], "rejected": True}, key)

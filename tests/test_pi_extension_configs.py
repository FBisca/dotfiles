"""Pi extension configs: rtk-optimizer, ollama-cloud and permission-system bases merged under the user's live files."""

import json
import shutil
import subprocess
import unittest

from support import ROOT, HomeCase

BASE = json.loads((ROOT / "agents/.pi/settings.base.json").read_text())
RTK_BASE = ROOT / "agents/.pi/rtk-optimizer.base.json"
OLLAMA_BASE = ROOT / "agents/.pi/ollama-cloud.base.json"
PERMISSION_BASE = ROOT / "agents/.pi/permission-system.base.json"


class PiExtensionConfigsTest(HomeCase):
    """install.sh against a temp HOME: the three extension config merges only."""

    def agent_dir(self):
        return self.home / ".pi" / "agent"

    def rtk_path(self):
        return self.agent_dir() / "extensions" / "pi-rtk-optimizer" / "config.json"

    def ollama_path(self):
        return self.agent_dir() / "ollama-cloud.json"

    def permission_path(self):
        return self.agent_dir() / "extensions" / "pi-permission-system" / "config.json"

    def all_paths(self):
        return (self.rtk_path(), self.ollama_path(), self.permission_path())

    def test_the_tracked_base_declares_the_packages(self):
        self.assertIn("npm:pi-rtk-optimizer@0.9.0", BASE["packages"])
        self.assertIn("npm:pi-ollama-cloud", BASE["packages"])
        self.assertIn("npm:@gotgenes/pi-permission-system", BASE["packages"])

    def test_a_new_home_gets_the_configs_where_the_extensions_look(self):
        self.install()
        for path, base in ((self.rtk_path(), RTK_BASE), (self.ollama_path(), OLLAMA_BASE),
                           (self.permission_path(), PERMISSION_BASE)):
            self.assertTrue(path.is_file(), f"the extension reads {path}")
            self.assertEqual(json.loads(path.read_text()), json.loads(base.read_text()))

    def test_the_users_own_values_win_over_the_tracked_defaults(self):
        rtk = self.rtk_path()
        rtk.parent.mkdir(parents=True, exist_ok=True)
        rtk.write_text(json.dumps({"enabled": False, "outputCompaction": {"truncate": {"maxChars": 5000}}}))
        ollama = self.ollama_path()
        ollama.parent.mkdir(parents=True, exist_ok=True)
        ollama.write_text(json.dumps({"webTools": True}))
        permission = self.permission_path()
        permission.parent.mkdir(parents=True, exist_ok=True)
        permission.write_text(json.dumps({"permission": {"bash": {"sudo *": "deny"}}}))
        self.install()
        merged = json.loads(rtk.read_text())
        self.assertIs(merged["enabled"], False, "the user's own value wins")
        self.assertEqual(merged["outputCompaction"]["truncate"]["maxChars"], 5000)
        tracked = json.loads(RTK_BASE.read_text())
        self.assertEqual(merged["mode"], tracked["mode"], "the tracked default still fills the gap")
        self.assertEqual(merged["outputCompaction"]["aggregateTestOutput"],
                         tracked["outputCompaction"]["aggregateTestOutput"])
        merged_ollama = json.loads(ollama.read_text())
        self.assertIs(merged_ollama["webTools"], True)
        self.assertIs(merged_ollama["usageStatus"], json.loads(OLLAMA_BASE.read_text())["usageStatus"])
        merged_permission = json.loads(permission.read_text())
        self.assertEqual(merged_permission["permission"]["bash"]["sudo *"], "deny", "the user's own rule wins")
        tracked_permission = json.loads(PERMISSION_BASE.read_text())
        self.assertEqual(merged_permission["permission"]["path"], tracked_permission["permission"]["path"],
                         "the tracked denylist still fills the gap")
        self.assertEqual(merged_permission["permission"]["bash"]["rm -rf *"], "ask")

    def test_rerunning_the_installer_leaves_the_configs_alone(self):
        self.install()
        first = {path: path.read_bytes() for path in self.all_paths()}
        self.install()
        for path in self.all_paths():
            self.assertEqual(path.read_bytes(), first[path])
            self.assertEqual(list(path.parent.glob(path.name + ".bak-*")), [])

    def test_invalid_live_configs_are_backed_up_and_left_untouched(self):
        for path in self.all_paths():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{not json")
        done = self.install()
        for path in self.all_paths():
            self.assertEqual(path.read_text(), "{not json")
            self.assertEqual(len(list(path.parent.glob(path.name + ".bak-*"))), 1)
        self.assertIn("not valid JSON", done.stdout + done.stderr)

    def test_neither_base_nor_generated_config_holds_a_credential(self):
        for base in (RTK_BASE, OLLAMA_BASE, PERMISSION_BASE):
            text = base.read_text().lower()
            for secret in ("api_key", "apikey", "bearer", "password", "secret", "ollama_api_key"):
                self.assertNotIn(secret, text, f"{base.name}: {secret}")
        self.install()
        for path in self.all_paths():
            text = path.read_text().lower()
            for secret in ("api_key", "apikey", "bearer", "password", "secret", "ollama_api_key"):
                self.assertNotIn(secret, text, f"{path.name}: {secret}")

    def test_the_permission_denylist_keeps_the_catch_all_first(self):
        """Last-match-wins: a catch-all after the denies would shadow them."""
        policy = json.loads(PERMISSION_BASE.read_text())["permission"]
        for surface in ("path", "bash", "external_directory"):
            keys = list(policy[surface].keys())
            self.assertEqual(keys[0], "*", f"{surface}: the catch-all must come first")
        path = policy["path"]
        self.assertEqual(path["*.env.example"], "allow", "templates stay readable")
        self.assertEqual(path["~/.pi/agent/auth.json"], "deny")

    def test_outside_cwd_asks_except_the_work_hubs(self):
        config = json.loads(PERMISSION_BASE.read_text())
        ext = config["permission"]["external_directory"]
        self.assertEqual(ext["*"], "ask")
        for hub in ("~/developer/*", "~/claude/*", "~/ulixee-cloud/*", "~/ocr-test/*", "~/.agents/*",
                    "~/.config/orchestrate/*", "~/.pub-cache", "~/.pub-cache/*",
                    "/tmp", "/tmp/*", "/private/tmp", "/private/tmp/*"):
            self.assertEqual(ext.get(hub), "allow", hub)
        self.assertNotIn("~/Library/*", ext, "personal dirs stay behind the prompt")
        self.assertEqual(config["promptTimeoutMs"], 60000, "unanswered prompts deny, not hang")
        self.assertIn("~/.pi/agent/*.json", config["piInfrastructureReadPaths"])

    def test_the_xargs_dart_flutter_link_is_in_the_chain(self):
        """The wrapper floor ignores bash rules, so only a named authorizer link can answer it."""
        config = json.loads(PERMISSION_BASE.read_text())
        self.assertIn("xargs-dart-flutter", config["authorizerChain"])

    def test_the_timeout_shell_link_is_in_the_chain(self):
        """`timeout N bash -c '…'` hits the same wrapper floor, so its link must be named too."""
        config = json.loads(PERMISSION_BASE.read_text())
        self.assertIn("timeout-shell", config["authorizerChain"])


XARGS_LINK = ROOT / "agents/.pi/extensions/xargs-dart-flutter.ts"
XARGS_PROBE = """
import { authorize } from %s;
const allow = { checkPermission: (_s, v) => ({ state: v.startsWith("dart fix") ? "ask" : "allow" }) };
const floor = "<indirection-bash-wrapper>";
const ask = (command, extra = {}) => ({ accessIntent: { surface: "bash", askingUnits: [{ command, floor, matchedPattern: floor, ...extra }] } });
const verdict = (c, e) => authorize(ask(c, e), allow).kind;
console.log(JSON.stringify({
  test: verdict("xargs -r flutter test"),
  timeouts: verdict("timeout 360 xargs -r timeout 240 flutter test --reporter expanded"),
  null0: verdict("xargs -0 dart format"),
  publish: verdict("xargs flutter pub publish"),
  run: verdict("xargs dart run tool/x.dart"),
  replace: verdict("xargs -I {} flutter test {}"),
  quoted: verdict("xargs flutter test --plain-name 'a b'"),
  innerAsk: verdict("xargs dart fix --apply"),
  userAsk: verdict("xargs -r flutter test", { matchedPattern: "xargs *" }),
  rm: verdict("xargs rm"),
  mixed: authorize({ accessIntent: { surface: "bash", askingUnits: [
    { command: "xargs -r flutter test", floor, matchedPattern: floor },
    { command: "xargs rm", floor, matchedPattern: floor }] } }, allow),
}));
"""


@unittest.skipUnless(shutil.which("node"), "node strips the extension's types")
class XargsDartFlutterLinkTest(unittest.TestCase):
    """The link allows only floored xargs units running a file-taking dart/flutter subcommand."""

    def test_verdicts(self):
        script = XARGS_PROBE % json.dumps(XARGS_LINK.as_uri())
        out = subprocess.run(["node", "--input-type=module", "-e", script],
                             capture_output=True, text=True, check=True).stdout
        v = json.loads(out)
        for case in ("test", "timeouts", "null0"):
            self.assertEqual(v[case], "allow_units", case)
        for case in ("publish", "run", "replace", "quoted", "innerAsk", "userAsk", "rm"):
            self.assertEqual(v[case], "defer", case)
        self.assertEqual(v["mixed"], {"kind": "allow_units", "units": ["xargs -r flutter test"]},
                         "a sibling unit keeps its prompt")


TIMEOUT_LINK = ROOT / "agents/.pi/extensions/timeout-shell.ts"
# A stand-in for the engine's query: splits a sequence the way the gate does and applies a
# slice of the base rules, so each verdict below depends on the inner commands alone.
TIMEOUT_PROBE = """
import { authorize } from %s;
const ASK = [/^git push --force/, /^git push -f /, /^rm -r/, /^rm -fr/, /^sudo /, /^xargs /, /^(ba)?sh -c/];
const query = { checkPermission(surface, v) {
  if (surface === "bash") {
    const parts = v.split(/&&|\\|\\||;|\\|/).map((p) => p.trim());
    return { state: parts.some((p) => ASK.some((r) => r.test(p))) ? "ask" : "allow" };
  }
  if (surface === "path") return { state: /\\.env$/.test(v) ? "deny" : "allow" };
  if (surface === "external_directory") return { state: /^(\\/|\\.\\.)/.test(v) ? "ask" : "allow" };
  return { state: "allow" };
} };
const floor = "<indirection-bash-wrapper>";
const unit = (command, extra = {}) => ({ command, floor, matchedPattern: floor, ...extra });
const verdict = (c, e) => authorize({ accessIntent: { surface: "bash", askingUnits: [unit(c, e)] } }, query).kind;
console.log(JSON.stringify({
  vitest: verdict(`timeout 180 bash -c 'cd apps/api && ./node_modules/.bin/vitest run --project unit test/x.test.ts -t "name"'`),
  pipe: verdict("timeout 300 bash -c 'pnpm test | tail -40'"),
  options: verdict("timeout --foreground -k 5 180 sh -ec 'pnpm lint || true; pnpm typecheck'"),
  forcePush: verdict("timeout 60 bash -c 'cd apps/api && git push --force origin main'"),
  forcePushDouble: verdict('timeout 5 bash -c "git push --force"'),
  rm: verdict("timeout 5 bash -c 'pnpm build; rm -rf dist'"),
  xargs: verdict("timeout 5 bash -c 'ls | xargs rm'"),
  nested: verdict(`timeout 5 bash -c 'bash -c "git push --force"'`),
  env: verdict("timeout 5 bash -c 'cat apps/api/.env'"),
  envOption: verdict("timeout 5 bash -c 'node --env-file=.env x.js'"),
  outside: verdict("timeout 5 bash -c 'cat /etc/hosts'"),
  parent: verdict("timeout 5 bash -c 'cd .. && pnpm test'"),
  substitution: verdict("timeout 5 bash -c 'echo $(git push --force)'"),
  backtick: verdict("timeout 5 bash -c 'echo `id`'"),
  redirect: verdict("timeout 5 bash -c 'pnpm test > out.log'"),
  background: verdict("timeout 5 bash -c 'pnpm dev & pnpm test'"),
  doubleQuotedVar: verdict('timeout 5 bash -c "pnpm test $ARGS"'),
  login: verdict("timeout 5 bash -lc 'pnpm test'"),
  extraArgs: verdict("timeout 5 bash -c 'pnpm test' x"),
  noTimeout: verdict("bash -c 'pnpm test'"),
  userAsk: verdict("timeout 5 bash -c 'pnpm test'", { matchedPattern: "timeout *" }),
  otherFloor: verdict("timeout 5 bash -c 'pnpm test'", { floor: "<opaque-bash-wrapper>", matchedPattern: "<opaque-bash-wrapper>" }),
  mixed: authorize({ accessIntent: { surface: "bash", askingUnits: [
    unit("timeout 5 bash -c 'pnpm test'"), unit("timeout 5 bash -c 'git push -f origin x'")] } }, query),
}));
"""


@unittest.skipUnless(shutil.which("node"), "node strips the extension's types")
class TimeoutShellLinkTest(unittest.TestCase):
    """The link allows a floored `timeout N bash -c '<seq>'` only when every inner command would be."""

    def test_verdicts(self):
        script = TIMEOUT_PROBE % json.dumps(TIMEOUT_LINK.as_uri())
        out = subprocess.run(["node", "--input-type=module", "-e", script],
                             capture_output=True, text=True, check=True).stdout
        v = json.loads(out)
        for case in ("vitest", "pipe", "options"):
            self.assertEqual(v[case], "allow_units", case)
        for case in ("forcePush", "forcePushDouble", "rm", "xargs", "nested", "env", "envOption", "outside",
                     "parent", "substitution", "backtick", "redirect", "background", "doubleQuotedVar",
                     "login", "extraArgs", "noTimeout", "userAsk", "otherFloor"):
            self.assertEqual(v[case], "defer", case)
        self.assertEqual(v["mixed"], {"kind": "allow_units", "units": ["timeout 5 bash -c 'pnpm test'"]},
                         "a sibling force-push keeps its prompt")


if __name__ == "__main__":
    unittest.main()

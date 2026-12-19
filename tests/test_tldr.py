"""/tldr: the Claude mod and the Pi extension share one rule, and Pi draws the fence (display only)."""

import json
import re
import shutil
import subprocess
import unittest

from support import ROOT


EXTENSION = ROOT / "agents/.pi/extensions/tldr.ts"
MOD = ROOT / "agents/.claude/mods/tldr"
PROBE = """
import extension, { drawTldr } from %s;
const handlers = {}, statuses = [], entries = [], notes = [];
let command, transformer;
extension({
  on: (name, handler) => { handlers[name] = handler; },
  registerCommand: (name, options) => { command = { name, ...options }; },
  registerMarkdownTransformer: (fn, options) => { transformer = { fn, options }; },
  appendEntry: (customType, data) => entries.push({ type: "custom", customType, data }),
});
const ctx = {
  ui: { setStatus: (_key, text) => statuses.push(text ?? null), notify: (text) => notes.push(text) },
  sessionManager: { getBranch: () => entries },
};
const sections = {};
const ask = () => { handlers.before_agent_start({ systemPromptOptions: { sections } }); return sections.tldr_mode ?? null; };
const start = () => handlers.session_start({}, ctx);
await start();
const byDefault = ask();
await command.handler("", ctx);
const on = ask();
await start();
const resumed = ask();
await command.handler("maybe", ctx);
const afterTypo = ask();
await command.handler("off", ctx);
console.log(JSON.stringify({
  name: command.name, types: transformer.options.messageTypes,
  byDefault, on, resumed, afterTypo, off: ask(), statuses,
  full: drawTldr("Body\\n\\n```tldr\\nresult: Both work\\nnext: one\\nnext: run `x` now\\nwatch out: **slow** disk\\ngit: main\\n```\\n"),
  streaming: drawTldr("Body\\n\\n```tldr\\nresult: Both"),
  oldName: drawTldr("```tldr\\nrisk: app.ts\\n```"),
  prose: drawTldr("```tldr\\njust prose\\n```"),
  other: drawTldr("```sh\\nresult: x\\n```"),
}));
"""


class TldrRuleTest(unittest.TestCase):
    def test_claude_and_pi_give_the_model_the_same_rule(self):
        rules = [re.search(r"const RULE = `(.*?[^\\])`\n?;?", path.read_text(), re.S).group(1)
                 for path in (MOD / "hooks/rule.ts", EXTENSION)]
        self.assertIn("applies the 80/20 rule", rules[0])
        self.assertIn("Never put a secret in it.", rules[0])
        self.assertEqual(rules[0], rules[1])

    def test_claude_loads_the_mod_from_where_stow_links_it(self):
        env = json.loads((ROOT / "agents/.claude/settings.base.json").read_text())["env"]
        self.assertEqual(env["CLAUDE_CODE_PLUGIN_DIRS"], "~/.claude/mods/tldr")
        self.assertTrue((MOD / ".claude-plugin/plugin.json").is_file())


@unittest.skipUnless(shutil.which("node"), "node strips the extension's types")
class PiTldrTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        done = subprocess.run(["node", "--input-type=module", "-e", PROBE % json.dumps(EXTENSION.as_uri())],
                              text=True, capture_output=True, check=False)
        if done.returncode:
            raise AssertionError(done.stderr)
        cls.out = json.loads(done.stdout)

    def test_it_is_off_until_asked_and_survives_a_resume(self):
        self.assertEqual(self.out["name"], "tldr")
        self.assertIsNone(self.out["byDefault"])
        self.assertIn("TLDR mode is on", self.out["on"])
        self.assertEqual(self.out["resumed"], self.out["on"])
        self.assertEqual(self.out["afterTypo"], self.out["on"], "a typo changes nothing")
        self.assertIsNone(self.out["off"])
        self.assertEqual(self.out["statuses"], [None, "tldr", "tldr", None])

    def test_only_a_readable_tldr_fence_in_an_answer_is_redrawn(self):
        self.assertEqual(self.out["types"], ["assistant"])
        plain = "\x1b[22;23;39m"
        self.assertEqual(self.out["full"].rstrip("\n").split("\n>\n"), [
            f"Body\n\n> {plain}**TLDR**",
            f"> {plain}\x1b[32m✓ Result\x1b[39m  \n> {plain}Both work",
            f"> {plain}\x1b[34m→ Next\x1b[39m  \n> {plain}1. One  \n> {plain}2. Run `x`{plain} now",
            f"> {plain}\x1b[31m! Watch Out\x1b[39m  \n> {plain}**Slow** disk",
            f"> {plain}\x1b[2m⎇ Git\x1b[22m  \n> {plain}main",
        ])
        self.assertTrue(self.out["streaming"].endswith(f"{plain}Both"), "drawn while it streams")
        self.assertIn(f"! Watch Out\x1b[39m  \n> {plain}app.ts", self.out["oldName"])
        self.assertEqual(self.out["prose"], "```tldr\njust prose\n```")
        self.assertEqual(self.out["other"], "```sh\nresult: x\n```")


if __name__ == "__main__":
    unittest.main()

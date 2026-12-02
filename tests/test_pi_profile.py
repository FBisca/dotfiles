"""Model profile changes through the CLI against an isolated Pi home."""

import json
import subprocess

from support import ROOT, HomeCase


CLI = ROOT / "bin/bin/pi-profile"


class PiProfileTest(HomeCase):
    def profile(self, *args, check=True):
        result = subprocess.run(
            [str(CLI), *args], env=self.env(), cwd=self.tmp,
            capture_output=True, text=True, timeout=15,
        )
        if check:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def configure(self):
        agent = self.home / ".pi/agent"
        agent.mkdir(parents=True)
        self.settings = agent / "settings.json"
        self.settings.write_text(json.dumps({
            "defaultProvider": "qwen-token-plan",
            "defaultModel": "qwen4-max-preview",
            "defaultTools": ["+codemode"],
            "modelThinkingLevels": {"openai/gpt-6.2-sol": "high", "minimax/flash": "max"},
        }) + "\n")
        self.instructions = agent / "AGENTS.md"
        self.instructions.write_text(
            (ROOT / "agents/.agents/AGENTS.md").read_text().replace("@RTK.md\n", "")
            + "\n" + (ROOT / "agents/.pi/AGENTS.md").read_text()
        )
        self.routes = self.home / ".config/orchestrate/routes-pi.json"
        self.routes.parent.mkdir(parents=True)
        self.routes.write_text(json.dumps({
            "version": 1,
            "routes": [
                {"class": klass, "backend": "pi", "model": "ollama-cloud/deepseek"}
                for klass in ("small", "medium", "large")
            ],
        }) + "\n")

    def test_gpt_profile_switches_pi_planning_and_orchestrator_together(self):
        self.configure()
        self.profile("use", "gpt")

        settings = json.loads(self.settings.read_text())
        self.assertEqual(
            (settings["defaultProvider"], settings["defaultModel"], settings.get("defaultThinkingLevel")),
            ("openai", "gpt-6.2-sol", "medium"),
        )
        self.assertEqual(settings["defaultTools"], ["+codemode"])
        self.assertEqual(settings["modelThinkingLevels"], {
            "openai/gpt-6.2-sol": "medium", "openai/gpt-6.1-terra": "medium", "minimax/flash": "max",
        })
        instructions = self.instructions.read_text()
        self.assertRegex(instructions, r"(?m)^\| medium \| .*openai/gpt-6\.1-terra.*medium")
        self.assertIn("minimax/MiniMax-M3.1-Flash", instructions)
        self.assertIn("## Codemode", instructions)
        routes = json.loads(self.routes.read_text())
        self.assertEqual(routes["routes"], [
            {"class": "small", "backend": "pi", "model": "ollama-cloud/deepseek"},
            {"class": "medium", "backend": "pi", "model": "openai/gpt-6.1-terra", "effort": "medium"},
            {"class": "large", "backend": "pi", "model": "ollama-cloud/deepseek"},
        ])
        self.assertEqual(routes["steps"], [
            {"step": "implementer", "backend": "pi", "model": "openai/gpt-6.2-sol", "effort": "medium"},
            {"step": "reviewer", "backend": "pi", "model": "openai/gpt-6.2-sol", "effort": "high"},
        ])

    def test_rollback_restores_first_configuration_bytes_modes_and_symlinks(self):
        self.configure()
        target = self.tmp / "original-routes.json"
        self.routes.rename(target)
        self.routes.symlink_to("../../../original-routes.json")
        self.settings.chmod(0o640)
        before = {path: path.read_bytes() for path in (self.settings, self.instructions, self.routes)}

        self.profile("use", "gpt")
        self.profile("use", "gpt")
        self.assertFalse(self.routes.is_symlink())
        self.assertEqual(target.read_bytes(), before[self.routes])
        self.profile("rollback")

        self.assertEqual({path: path.read_bytes() for path in before}, before)
        self.assertEqual(self.settings.stat().st_mode & 0o777, 0o640)
        self.assertTrue(self.routes.is_symlink())
        self.assertEqual(str(self.routes.readlink()), "../../../original-routes.json")

    def test_user_profile_switch_replaces_model_preferences_and_keeps_other_settings(self):
        self.configure()
        built_ins = self.profile("list").stdout.splitlines()
        custom = self.home / ".config/pi-profile/profiles/other.json"
        custom.parent.mkdir(parents=True)
        custom.write_text(json.dumps({
            "default": {"model": "minimax/flash", "effort": "max"},
            "planning": {"model": "ollama-cloud/gather", "effort": "high"},
            "implementer": {"model": "ollama-cloud/build", "effort": "low"},
            "reviewer": {"model": "ollama-cloud/review", "effort": "max"},
        }))
        self.profile("use", "gpt")
        settings = json.loads(self.settings.read_text())
        settings["newUserSetting"] = {"theme": "dark"}
        self.settings.write_text(json.dumps(settings))
        self.profile("use", "other")

        settings = json.loads(self.settings.read_text())
        self.assertEqual(
            (settings["defaultProvider"], settings["defaultModel"], settings["defaultThinkingLevel"]),
            ("minimax", "flash", "max"),
        )
        self.assertEqual(settings["modelThinkingLevels"], {
            "openai/gpt-6.2-sol": "high", "minimax/flash": "max", "ollama-cloud/gather": "high",
        })
        self.assertEqual(settings["newUserSetting"], {"theme": "dark"})
        self.assertRegex(self.instructions.read_text(), r"(?m)^\| medium \| .*ollama-cloud/gather.*high")
        routes = json.loads(self.routes.read_text())
        self.assertEqual(routes["steps"][-1], {
            "step": "reviewer", "backend": "pi", "model": "ollama-cloud/review", "effort": "max",
        })
        self.assertEqual(self.profile("list").stdout.splitlines(), sorted([*built_ins, "other"]))

    def test_installer_preserves_active_profile_when_regenerating_pi_instructions(self):
        self.configure()
        self.profile("use", "gpt")
        self.install("--pi-only")

        instructions = self.instructions.read_text()
        self.assertRegex(instructions, r"(?m)^\| medium \| .*openai/gpt-6\.1-terra.*medium")
        self.assertIn("## Codemode", instructions)
        self.assertNotIn("@RTK.md", instructions)
        settings = json.loads(self.settings.read_text())
        self.assertEqual(settings["defaultModel"], "gpt-6.2-sol")
        self.assertEqual(settings["modelThinkingLevels"]["openai/gpt-6.2-sol"], "medium")

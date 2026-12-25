"""Pi bootstrap: additive settings, skill discovery, secret safety, the runtime MCP server in Pi (S2-S6)."""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from support import ROOT, HomeCase, make_skills

NEEDED_TOOLS = ["git", "python3", "sh", "bash", "dirname", "basename", "cp", "mv", "rm", "cmp", "date",
                 "grep", "find", "sed", "mkdir", "cat", "chmod", "ls", "readlink", "mktemp", "env", "ln"]
# The user's provider choice lives in the base settings; the installer adds none of its own.
BASE_PROVIDER = json.loads((ROOT / "agents/.pi/settings.base.json").read_text()).get("defaultProvider")


class PiBootstrapTest(HomeCase):
    """install.sh against a temp HOME: the Pi path only, never Claude Code or Codex."""

    def agent_dir(self):
        return self.home / ".pi" / "agent"

    def settings(self):
        return json.loads((self.agent_dir() / "settings.json").read_text())

    def pi_only_env(self):
        """A PATH without the Pi binary, to test the missing prerequisite."""
        binaries = self.tmp / "bin-nopi"
        binaries.mkdir(exist_ok=True)
        for name in NEEDED_TOOLS:
            real = shutil.which(name)
            if real:
                (binaries / name).symlink_to(real)
        return {"PATH": str(binaries)}

    # S2: the Pi path is additive and leaves the other tools alone.
    def test_new_home_gets_pi_settings_and_no_credentials(self):
        """S2 S4 a new home gets the Pi base settings and no credentials."""
        self.install()
        live = self.agent_dir() / "settings.json"
        self.assertTrue(live.is_file())
        settings = self.settings()
        self.assertIs(settings["enableSkillCommands"], True)
        self.assertEqual(settings.get("defaultProvider"), BASE_PROVIDER, "no provider is picked without the user choosing one")
        self.assertFalse((self.agent_dir() / "auth.json").exists(), "the installer never writes credentials")
        self.assertFalse((self.agent_dir() / "models.json").exists())
        # "qwen-token-plan" is a provider id, not a credential.
        text = live.read_text().lower().replace("qwen-token-plan", "")
        for secret in ("api_key", "apikey", "bearer", "password", "secret", "token"):
            self.assertNotIn(secret, text, secret)

    def test_existing_pi_settings_keep_the_user_keys(self):
        """S2 the user's own Pi settings survive the merge."""
        (self.agent_dir()).mkdir(parents=True)
        live = self.agent_dir() / "settings.json"
        live.write_text(json.dumps({"defaultModel": "MiniMax-M3.1-Flash", "lastChangelogVersion": "1.5.0"}))
        self.install()
        settings = self.settings()
        self.assertEqual(settings["defaultModel"], "MiniMax-M3.1-Flash")
        self.assertEqual(settings["lastChangelogVersion"], "1.5.0")
        self.assertIs(settings["enableSkillCommands"], True)
        backups = list(self.agent_dir().glob("settings.json.bak-*"))
        self.assertEqual(len(backups), 1, "the previous file is backed up")
        self.assertEqual(json.loads(backups[0].read_text())["defaultModel"], "MiniMax-M3.1-Flash")

    def test_invalid_pi_settings_are_backed_up_and_left_untouched(self):
        """S2 a broken live file is backed up, not replaced."""
        (self.agent_dir()).mkdir(parents=True)
        live = self.agent_dir() / "settings.json"
        live.write_text("{not json")
        done = self.install()
        self.assertEqual(live.read_text(), "{not json")
        self.assertEqual(len(list(self.agent_dir().glob("settings.json.bak-*"))), 1)
        self.assertIn("not valid JSON", done.stdout + done.stderr)

    def test_rerunning_the_installer_leaves_pi_settings_alone(self):
        """S2 the installer is idempotent for the Pi settings."""
        self.install()
        live = self.agent_dir() / "settings.json"
        first = live.read_text()
        self.install()
        self.assertEqual(live.read_text(), first)
        self.assertEqual(list(self.agent_dir().glob("settings.json.bak-*")), [])

    def test_a_symlinked_pi_settings_file_is_replaced_without_touching_its_target(self):
        """S2 a symlinked live file is replaced without touching its target."""
        target = self.tmp / "pi-settings.json"
        target.write_text(json.dumps({"defaultModel": "MiniMax-M3.1-Flash"}))
        self.agent_dir().mkdir(parents=True)
        live = self.agent_dir() / "settings.json"
        live.symlink_to(target)
        self.install()
        self.assertFalse(live.is_symlink())
        self.assertEqual(target.read_text(), json.dumps({"defaultModel": "MiniMax-M3.1-Flash"}))
        self.assertEqual(self.settings()["defaultModel"], "MiniMax-M3.1-Flash")
        self.assertEqual(len(list(self.agent_dir().glob("settings.json.bak-*"))), 1)

    def test_a_pi_directory_that_is_not_a_directory_is_left_alone(self):
        """S6 a conflicting path is reported and left alone."""
        (self.home / ".pi").write_text("not a directory")
        done = self.install()
        self.assertIn("is not a directory", done.stdout + done.stderr)
        self.assertEqual((self.home / ".pi").read_text(), "not a directory")

    def test_the_private_overlay_sets_the_provider_and_is_not_tracked(self):
        """S4 the provider choice lives in the private overlay, never in the repo."""
        overlay = self.tmp / "overlay"
        overlay.mkdir()
        (overlay / "pi-settings.json").write_text(json.dumps({"defaultProvider": "minimax",
                                                              "defaultThinkingLevel": "low"}))
        self.install(DOTFILES_PRIVATE=overlay)
        settings = self.settings()
        self.assertEqual(settings["defaultProvider"], "minimax")
        self.assertEqual(settings["defaultThinkingLevel"], "low")
        tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        self.assertNotIn("pi-settings.json", tracked)

    def test_a_missing_pi_binary_is_reported_and_no_provider_is_chosen(self):
        """S6 a missing Pi is a clear prerequisite error, with no provider fallback."""
        done = self.install(**self.pi_only_env())
        self.assertIn("Pi is not installed", done.stdout + done.stderr)
        self.assertIn("https://pi.dev/install.sh", done.stdout + done.stderr)
        self.assertEqual(self.settings().get("defaultProvider"), BASE_PROVIDER, "a missing Pi never falls back to another provider")

    # S3: the skills Pi finds are the ones already linked, and a missing one is reported.
    def test_pi_reports_the_linked_skills_and_the_missing_prerequisites(self):
        """S3 the installed skills are reported and a missing one is not invented."""
        make_skills(self.skills, ["start-planning"])
        done = self.install()
        output = done.stdout + done.stderr
        self.assertIn("Pi skill ready: start-planning", output)
        self.assertIn("missing Pi skill prerequisite: grilling", output)
        self.assertFalse((self.home / ".agents/skills/grilling").exists(), "a missing skill is never invented")
        for name in ("alpha", "beta", "start-planning"):
            link = self.home / ".agents/skills" / name
            self.assertTrue(link.is_symlink(), name)
            self.assertTrue((link / "SKILL.md").is_file(), name)

    def test_a_user_file_inside_a_skill_directory_survives_a_rerun(self):
        """S2 S3 the shared skill links survive a rerun."""
        note = self.home / ".agents/skills/alpha/NOTE.md"
        self.install()
        note.write_text("mine")
        self.install()
        self.assertEqual(note.read_text(), "mine")
        self.assertTrue((self.home / ".agents/skills/alpha").is_symlink())

    # S5: Pi gets the agent-runtime MCP server; the host policy is what authorises its tools.
    def test_the_agent_runtime_mcp_server_is_registered_for_pi(self):
        """S5 the agent-runtime MCP server is registered in Pi's user-level configuration."""
        self.install()
        servers = json.loads((self.agent_dir() / "mcp.json").read_text())["mcpServers"]
        self.assertIn("agent-runtime", servers, "Pi finds the agent-runtime server")
        entry = servers["agent-runtime"]
        self.assertEqual(entry["command"], "python3")
        self.assertEqual(entry["args"], [str(self.runtime / "server" / "mcp_server.py")])
        self.assertEqual(entry["env"], {"AGENT_RUNTIME_DISPATCH": "1"})
        # Deferred, so Pi's tool_search finds them; report stays declared for workers.
        self.assertEqual(entry["exposure"], "deferred")
        self.assertEqual(entry["toolExposure"], {"report": "direct"})
        # The one line Pi lists for a deferred server: it says what the tools are for.
        for tool in ("spawn", "wait", "stop"):
            self.assertIn(tool, entry["description"])
        self.assertEqual(entry["timeout"], 600)

    def test_the_user_own_pi_mcp_servers_survive_the_registration(self):
        """S5 the user's own MCP servers stay, and the previous file is backed up."""
        (self.agent_dir()).mkdir(parents=True)
        mcp = self.agent_dir() / "mcp.json"
        mcp.write_text(json.dumps({"mcpServers": {
            "filesystem": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "."]},
        }}))
        self.install()
        servers = json.loads(mcp.read_text())["mcpServers"]
        self.assertIn("filesystem", servers, "other MCP servers stay")
        self.assertIn("agent-runtime", servers)
        backups = list(self.agent_dir().glob("mcp.json.bak-*"))
        self.assertEqual(len(backups), 1, "the previous file is backed up")
        self.assertIn("filesystem", json.loads(backups[0].read_text())["mcpServers"])

    def test_rerunning_the_installer_leaves_the_pi_mcp_file_untouched(self):
        """S5 the registration is idempotent: a rerun changes nothing and writes no backup."""
        self.install()
        mcp = self.agent_dir() / "mcp.json"
        first = mcp.read_bytes()
        self.install()
        self.assertEqual(mcp.read_bytes(), first)
        self.assertEqual(list(self.agent_dir().glob("mcp.json.bak-*")), [])

    def test_a_broken_pi_mcp_file_is_backed_up_and_left_untouched(self):
        """S5 a broken live file is backed up, not replaced."""
        (self.agent_dir()).mkdir(parents=True)
        mcp = self.agent_dir() / "mcp.json"
        mcp.write_text("{not json")
        done = self.install()
        self.assertEqual(mcp.read_text(), "{not json")
        self.assertEqual(len(list(self.agent_dir().glob("mcp.json.bak-*"))), 1)
        self.assertIn("is not valid JSON", done.stdout + done.stderr)

    def test_without_a_runtime_no_pi_mcp_entry_is_invented(self):
        """S5 a missing runtime is a reported prerequisite, never an invented entry."""
        done = self.install("--pi-only", AGENT_RUNTIME_DIR=str(self.tmp / "no-runtime"))
        output = done.stdout + done.stderr
        self.assertIn("agent-runtime MCP server", output)
        self.assertFalse((self.agent_dir() / "mcp.json").exists())

    def test_pi_only_links_the_agent_runtime_extension(self):
        """S5 Pi loads the runtime's extension from the checkout, so a rerun picks up its changes."""
        self.install("--pi-only")
        link = self.agent_dir() / "extensions" / "agent-runtime"
        self.assertTrue(link.is_symlink(), "linked, not copied")
        self.assertEqual(link.resolve(), (self.runtime / "extensions" / "agent-runtime").resolve())
        self.install("--pi-only")
        self.assertTrue(link.is_symlink(), "a rerun keeps the link")

    def test_a_user_own_agent_runtime_extension_is_left_alone(self):
        """S5 a real directory at the link's place is the user's: reported, never replaced."""
        own = self.agent_dir() / "extensions" / "agent-runtime"
        own.mkdir(parents=True)
        (own / "index.js").write_text("// mine\n")
        done = self.install("--pi-only")
        self.assertFalse(own.is_symlink())
        self.assertEqual((own / "index.js").read_text(), "// mine\n")
        self.assertIn(str(own), done.stdout + done.stderr)

    def test_without_a_runtime_no_extension_is_linked(self):
        """S5 a missing runtime is reported, never a dangling link."""
        done = self.install("--pi-only", AGENT_RUNTIME_DIR=str(self.tmp / "no-runtime"))
        self.assertFalse((self.agent_dir() / "extensions" / "agent-runtime").is_symlink())
        self.assertIn("agent-runtime Pi extension", done.stdout + done.stderr)

    def test_the_pi_host_policy_is_reported_and_never_invented(self):
        """S5 the policy that authorises a Pi lead is reported, never written by the installer."""
        done = self.install()
        output = done.stdout + done.stderr
        self.assertIn("hosts.json", output)
        self.assertFalse((self.home / ".config" / "agent-runtime" / "hosts.json").exists(),
                         "the installer never invents the authorization")

    def test_an_existing_pi_host_policy_is_reported_as_ready(self):
        """S5 a policy that is already there is left alone and reported as ready."""
        policy = self.home / ".config" / "agent-runtime" / "hosts.json"
        policy.parent.mkdir(parents=True)
        policy.write_text(json.dumps({"hosts": {"pi": {"mutations": True}}}))
        done = self.install()
        self.assertIn("Pi host policy ready", done.stdout + done.stderr)
        self.assertEqual(json.loads(policy.read_text())["hosts"]["pi"]["mutations"], True)

    # S2: Claude Code and Codex are untouched by the Pi path.
    def test_claude_and_codex_files_are_byte_for_byte_the_same_after_a_rerun(self):
        """S2 a rerun leaves the Claude Code and Codex files byte for byte the same."""
        self.install()
        claude = self.home / ".claude/settings.json"
        codex = self.home / ".codex/config.toml"
        skills = sorted((self.home / ".claude/skills").iterdir())
        before = (claude.read_bytes(), codex.read_bytes(), [(p.name, p.resolve()) for p in skills])
        self.install()
        after = (claude.read_bytes(), codex.read_bytes(),
                 [(p.name, p.resolve()) for p in sorted((self.home / ".claude/skills").iterdir())])
        self.assertEqual(before, after)

    def test_pi_only_leaves_claude_and_codex_untouched(self):
        """S2 --pi-only never touches the Claude Code or Codex configuration."""
        done = subprocess.run([str(ROOT / "install.sh"), "--no-stow", "--pi-only"], env=self.env(), cwd=self.tmp,
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue((self.agent_dir() / "settings.json").is_file())
        self.assertFalse((self.home / ".claude/settings.json").exists())
        self.assertFalse((self.home / ".codex/config.toml").exists())

    def test_pi_shell_commands_never_wait_on_a_git_editor(self):
        """Pi's bash tool has no terminal, so git must never open an editor: a rebase --continue hung in vim for hours."""
        self.install()
        self.assertEqual(self.settings()["shellCommandPrefix"], "export GIT_EDITOR=true")

    # S7: the RTK optimizer is declared for Pi, and its binary is a reported prerequisite.
    def test_the_pi_base_declares_the_rtk_optimizer_package(self):
        """S7 the tracked Pi base declares the RTK package, and the user's own packages survive."""
        (self.agent_dir()).mkdir(parents=True)
        live = self.agent_dir() / "settings.json"
        live.write_text(json.dumps({"packages": ["npm:pi-context-view", "npm:pi-rtk-optimizer@0.9.0"]}))
        self.install()
        packages = self.settings()["packages"]
        self.assertIn("npm:pi-rtk-optimizer@0.9.0", packages)
        self.assertIn("npm:pi-context-view", packages, "the user's own packages survive the merge")
        self.assertEqual(packages.count("npm:pi-rtk-optimizer@0.9.0"), 1, "the package is declared once")

    def test_the_installer_reports_the_rtk_binary_and_the_declared_packages(self):
        """S7 the installer reports the rtk prerequisite and the packages Pi will install."""
        done = self.install()
        output = done.stdout + done.stderr
        self.assertTrue((self.agent_dir() / "settings.json").is_file())
        self.assertIn("npm:pi-rtk-optimizer@0.9.0", output)
        self.assertRegex(output, r"rtk (found at|not installed)")

    def test_a_missing_rtk_binary_is_reported_and_the_install_still_succeeds(self):
        """S7 a missing rtk is a reported prerequisite, never a failure."""
        done = self.install(**self.pi_only_env())
        output = done.stdout + done.stderr
        self.assertIn("rtk not installed", output)
        self.assertIn("brew install rtk", output)
        self.assertTrue((self.agent_dir() / "settings.json").is_file())

    # S8: Pi reads instructions only from its agent dir, so the installer generates them.
    def test_new_home_gets_global_rules_plus_the_pi_section(self):
        """S8 the live AGENTS.md combines the shared rules and the Pi-only section."""
        self.install()
        live = self.agent_dir() / "AGENTS.md"
        text = live.read_text()
        shared = (ROOT / "agents/.agents/AGENTS.md").read_text()
        pi_only = (ROOT / "agents/.pi/AGENTS.md").read_text()
        self.assertIn(shared.splitlines()[0], text, "the global rules reach Pi")
        self.assertIn(pi_only, text, "the Pi-only section is appended")
        self.assertNotIn("@RTK.md", text, "Pi does not expand Claude-style imports; the dangling line is dropped")
        self.assertFalse(live.is_symlink())

    def test_rerunning_the_installer_leaves_pi_instructions_alone(self):
        """S8 the installer is idempotent for the Pi instructions."""
        self.install()
        live = self.agent_dir() / "AGENTS.md"
        first = live.read_text()
        self.install()
        self.assertEqual(live.read_text(), first)
        self.assertEqual(list(self.agent_dir().glob("AGENTS.md.bak-*")), [])

    def test_a_user_written_pi_instructions_file_is_backed_up(self):
        """S8 a differing live file is backed up, never silently lost."""
        self.agent_dir().mkdir(parents=True)
        live = self.agent_dir() / "AGENTS.md"
        live.write_text("my own rules\n")
        self.install()
        backups = list(self.agent_dir().glob("AGENTS.md.bak-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(), "my own rules\n")
        self.assertIn("Codemode", live.read_text())

    def test_a_symlinked_pi_instructions_file_is_replaced_without_touching_its_target(self):
        """S8 a symlinked live file is replaced without touching its target."""
        target = self.tmp / "pi-agents.md"
        target.write_text("old instructions\n")
        self.agent_dir().mkdir(parents=True)
        live = self.agent_dir() / "AGENTS.md"
        live.symlink_to(target)
        self.install()
        self.assertFalse(live.is_symlink())
        self.assertEqual(target.read_text(), "old instructions\n")

    def test_the_pi_base_enables_codemode_next_to_the_default_tools(self):
        """S8 codemode is additive: the default tools stay, mode on keeps direct calls."""
        self.install()
        settings = self.settings()
        self.assertIn("+codemode", settings["defaultTools"])
        self.assertIn("+tool_search", settings["defaultTools"])
        self.assertEqual(settings["codemode"]["mode"], "on")

    # S4: nothing secret is tracked in this repo.
    def test_tracked_pi_files_hold_no_credentials(self):
        """S4 no tracked file holds a credential or a private endpoint."""
        tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True,
                                 check=True).stdout.split("\0")
        for path in tracked:
            if not path or not (ROOT / path).is_file():
                continue
            try:
                text = (ROOT / path).read_text()
            except (UnicodeDecodeError, OSError):
                continue
            self.assertIsNone(re.search(r"sk-[A-Za-z0-9]{16,}", text), path)
            if path.startswith("agents/.pi/"):
                # A credential is a secret-named key holding a literal value, or a bearer header;
                # the bare words ("tokens" counted for the status bar, "qwen-token-plan") are fine.
                assigned = re.search(
                    r"(api_?key|password|secret|token)[\"']?\s*[:=]\s*[\"'][^\"'$\s]{8,}[\"']",
                    text, re.IGNORECASE)
                self.assertIsNone(assigned, f"{path}: {assigned and assigned.group(0)}")
                self.assertIsNone(re.search(r"bearer\s+[A-Za-z0-9._~+/-]{16,}", text, re.IGNORECASE), path)


if __name__ == "__main__":
    unittest.main()

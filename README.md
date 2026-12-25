# dotfiles

[![ci](https://github.com/FBisca/dotfiles/actions/workflows/ci.yml/badge.svg)](https://github.com/FBisca/dotfiles/actions/workflows/ci.yml)

My macOS setup, managed with [GNU Stow](https://www.gnu.org/software/stow/): shell, editor, git, terminal and the configuration for Claude Code and Codex. One `./install.sh` rebuilds it on a new machine, and it is idempotent, so it is also how I update this one.

It started as a fork of [rodrigopsasaki](https://github.com/rodrigopsasaki)'s dotfiles; thanks to him for the original structure.

## What is here

| Module | Contents |
|---|---|
| `git` | aliases, delta diffs, scoped identity overrides ([readme](git/README.md)) |
| `zsh` | modular config sourced from `.zshrc`, fzf, zoxide and yazi integration, a git-ignored secrets loader ([readme](zsh/README.md)) |
| `nvim` | Lua config; lazy.nvim bootstraps itself ([readme](nvim/README.md)) |
| `mise`, `gh`, `fzf`, `yazi` | runtimes, GitHub CLI, fuzzy finder, file manager ([mise](mise/README.md), [gh](gh/README.md)) |
| `ghostty`, `herdr`, `slack` | terminal and app settings |
| `Brewfile` | Homebrew formulae, casks and VS Code extensions: `brew bundle` |
| `agents` | Claude Code, Codex and Pi: base settings, custom agents, status line, instructions |
| `bin` | small scripts on `PATH`, e.g. `wait-checks` (block until a PR's checks finish) |

## How it fits together

Agent tooling is split across repositories so each part can be used on its own. This repo wires them to one machine.

```mermaid
flowchart LR
    D[dotfiles<br/>install.sh] -->|stow| H["~ (shell, git, editor, agent homes)"]
    D -->|clone + link| S[agent-skills<br/>skills and workflow]
    D -->|clone + install.sh| R[agent-runtime<br/>MCP server and hooks]
    S -->|symlinks| K["~/.claude/skills<br/>~/.agents/skills"]
    R -->|shims| B["~/.local/bin"]
    R -->|directory marketplace| C[Claude Code]
    B --> X[Codex]
    D -->|base config| M{merge}
    O[(private overlay<br/>not public)] -.->|machine and work specifics| M
    M --> L["~/.claude/settings.json<br/>~/.codex/config.toml"]
```

- [`agent-skills`](https://github.com/FBisca/agent-skills): the skills that take an idea to a spec, a plan and an orchestrated build.
- [`agent-runtime`](https://github.com/FBisca/agent-runtime): the MCP server that lets Claude Code and Codex delegate work to other agents.
- A private overlay holds what must not be public: auto-mode context, work paths, machine state.

## Install

Requirements: macOS, [`stow`](https://www.gnu.org/software/stow/), `git`, `python3` 3.11+, and [`gh`](https://cli.github.com/) authenticated with `gh auth login`.

```sh
git clone https://github.com/FBisca/dotfiles ~/developer/dotfiles
cd ~/developer/dotfiles
./install.sh
```

`install.sh` does five things, in order:

1. Clones `agent-skills` and `agent-runtime` into `~/developer` if they are missing.
2. Makes `~/.claude/skills` and `~/.agents/skills` real directories and symlinks every skill into both, so `npx skills add` installs and claude.ai's synced skills never write into a repo. An older symlinked layout is migrated: claude.ai's `synced/` and other real skills are moved over, and stale copies or build leftovers go to a timestamped folder under `~/.dotfiles-backup`. Nothing is deleted. If the old `dotfiles` Claude marketplace is still registered, the installer prints the one command that removes it.
3. Runs agent-runtime's installer, which links its shims into `~/.local/bin`.
4. Generates `~/.claude/settings.json` and `~/.codex/config.toml` from the tracked base files plus the private overlay (below).
5. Sets Pi up: `~/.pi/agent/settings.json` from `agents/.pi/settings.base.json` plus the private overlay, and reports the skills Pi will find. It never writes credentials and never installs the Pi binary.
6. Stows every module.

Options: `--upstream` also reinstalls the upstream skills that `agent-skills` lists in its lock file (`scripts/install-upstream.sh`), such as `impeccable`, the current upstream of the former `frontend-design` skill; `--no-stow` skips Stow; `--pi-only` links the skills and sets Pi up, leaving Claude Code and Codex alone. Directories and clone URLs are overridable with `AGENT_SKILLS_DIR`, `AGENT_RUNTIME_DIR`, `AGENT_SKILLS_REPO` and `AGENT_RUNTIME_REPO` (see `./install.sh --help`).

### Raycast dictation for Pi

`brew bundle` installs Raycast from the `Brewfile`. Dictation needs Raycast v2 on Apple Silicon with macOS Tahoe or later. If upgrading an existing v1 install, export a backup first, then use Raycast’s in-app update and migration rather than replacing the app through Homebrew.

1. In Raycast, run **Dictation** (not **Dictate to AI**). Grant Microphone and Accessibility permissions when prompted so Raycast can paste into the terminal.
2. Set the Dictation hotkey to `Fn` and set **System Settings → Keyboard → Press 🌐 / Fn key to → Do Nothing**. If you want to keep the system `Fn` action, use Right Shift as the Raycast hotkey instead.
3. Focus Pi’s prompt, hold the hotkey, speak, and release. Review the pasted transcript before pressing Enter. Find past transcripts in Raycast’s **Dictation History**.

The `Brewfile` manages the app, not the hotkey or permissions. Set those on each Mac. To restore Raycast settings, use **Import Settings & Data** in Raycast v2 and select only the categories you want (start with **Settings, Aliases & Hotkeys**). Keep encrypted `.rayconfig` exports outside Git: full exports can contain clipboard history and AI chats. See Raycast’s [Dictation](https://manual.raycast.com/ai/dictation) and [Import & Export](https://manual.raycast.com/import-export) guides.

### Private overlay

Public base config lives in `agents/.claude/settings.base.json` and `agents/.codex/config.base.toml`. Anything machine- or work-specific goes in an overlay kept outside this repo: `claude-settings.json` and `codex-config.toml` under `$DOTFILES_PRIVATE` (default `~/.config/dotfiles-private`). Claude's overlay also falls back to `~/.claude/private-overlay/settings.overlay.json`. The overlay is optional; without it the live files equal the base. Pi has its own overlay file there, `pi-settings.json` (see [Pi](#pi)).

`scripts/merge-config.py` deep-merges them: tables merge, arrays concatenate, later values win. A key ending in `!` in the overlay (`"args!" = [...]`) replaces the base value instead of concatenating, for argv-like arrays that must not grow. The result is parsed back before it atomically replaces the live file, so a bad overlay fails the install and leaves the existing file alone.

Both live files are generated, so edit the base or the overlay, not them. The tools do write into their own config at runtime, and re-running the installer does not revert that: when the live file is a regular file, these tables are carried over from it, live entries winning and base or overlay entries it lacks staying.

| File | Carried over from the live file |
|---|---|
| `~/.codex/config.toml` | `projects` (trust), `hooks.state` (trusted hook hashes), `notice`, `tui`, `plugins`, `marketplaces` |
| `~/.claude/settings.json` | `enabledPlugins`, `extraKnownMarketplaces`, `permissions` |

Anything else in a live file, including a `model` changed mid-session, is regenerated from the base and overlay. If the result differs from the live file, the previous copy is saved next to it as `*.bak-<timestamp>` first.

## Agent tooling

Claude Code and Codex are configured from `agents/`:

- `settings.base.json` and `config.base.toml`: shared defaults, merged with the overlay as above. Claude's default effort is `medium`; `modelSettings` sets each model's own level, keyed by the canonical id (`claude-sonnet-5-5`, not `claude-sonnet-5`). A model without an entry runs at the default.
- `.codex/worker.config.toml`: the profile agent-runtime gives Codex workers (`codex -p worker`): `gpt-6.1-terra` at medium effort. Codex reads a worker's model and effort from this file, not from `agents/implementer.toml`.
- `.config/agent-runtime/`: agent-runtime's launch profiles (`minimax` runs a Claude worker on MiniMax-M3.1-Flash) and that profile's permission allowlist. The API key stays a `$MINIMAX_API_KEY` reference.
- `agents/` in each home: custom agents, such as the `implementer` that orchestrated builds delegate to.
- `.claude/statusline.sh`: the status line (model, context bar, tokens used, effort).
- `.agents/AGENTS.md`: shared instructions, linked into both tools and generated into Pi's own `AGENTS.md` (see [Pi](#pi)).

Skills and the workflow they implement come from [`agent-skills`](https://github.com/FBisca/agent-skills); its [workflow guide](https://github.com/FBisca/agent-skills/blob/main/docs/workflow.md) explains idea, spec, plan, build. Delegation comes from [`agent-runtime`](https://github.com/FBisca/agent-runtime): Claude loads the plugin in place from `~/developer/agent-runtime` as a directory marketplace, so edits apply at the next Claude/Codex session. There is no update step, and version bumps are record-only. Codex reaches the same server and PreToolUse hook through `$HOME/.local/bin/agent-runtime-mcp` and `agent-runtime-hook`. The `codex()` shell wrapper adds `--no-daemon` inside Herdr terminals.

## Pi

[Pi](https://pi.dev) is a standalone harness that runs beside Claude Code and Codex. Its own installer owns the binary (`curl -fsSL https://pi.dev/install.sh | sh`); this repo never installs or updates it. `install.sh` only manages the user's Pi preferences, and only additively:

- `agents/.pi/settings.base.json` is the tracked Pi base, merged into `~/.pi/agent/settings.json`.
- `$DOTFILES_PRIVATE/pi-settings.json` is the optional private overlay for machine-specific settings. Start from `agents/.pi/pi-settings.example.json`. Use a profile to switch the Pi default, planning model and Orchestrator routes together.
- The live `~/.pi/agent/settings.json` belongs to the user: base and overlay are merged *under* it, so whatever Pi or the user wrote there survives. A file that is not valid JSON is backed up as `settings.json.bak-<timestamp>` and left untouched.
- The tracked base enables Pi's native codemode next to the default tools (`"+codemode"`, `codemode: { mode: "on", inlineBudget: 3000 }`): scripts can batch tool calls and filter output before it reaches the model, while direct tools stay available for single operations. The RTK optimizer stays enabled alongside it.
- The installer generates `~/.pi/agent/AGENTS.md` from the shared rules (`agents/.agents/AGENTS.md`), Pi's codemode policy (`agents/.pi/AGENTS.md`) and the active profile's medium-class mapping. It drops the `@RTK.md` import and backs up a differing live file as `AGENTS.md.bak-<timestamp>`.
- Skills are not copied or forked. Pi discovers the symlinks in `~/.agents/skills` that the installer already links, and the installer reports the skills it found and the ones that are missing (a missing skill is reported, never invented).
- The tracked base declares the `pi-rtk-optimizer` package, which Pi installs at its next start. It rewrites every bash command through [rtk](https://github.com/rtk-ai/rtk), which prints the compact form of git, build and test output instead of the raw one. The `rtk` binary is a prerequisite (`brew install rtk`); the installer detects it and reports it, and never installs it. Without the binary every command still runs, unchanged.
- The tracked base declares the `pi-web-search-lite` package too, and Pi's on-demand tool discovery (`"defaultTools": ["+tool_search"]`) is on, so the extension's `web_search` and `web_fetch` cost no context until the model needs them. The extension reads one file of its own, `~/.pi/agent/pi-web-search-lite/config.json`: `agents/.pi/pi-web-search-lite.config.json` holds the tracked defaults (exa, deferred, 3 results) and the installer merges them under the user's file, so the user's own values win and a rerun changes nothing.
- The search key is never written. The extension reads `EXA_API_KEY` from the environment, so it has to be exported (it lives in the zsh secrets); the installer reports the prerequisite and never prints the key.
- The tracked base declares `npm:pi-lens` too, at user scope, so real-time code feedback (LSP diagnostics, linters, structural analysis) is installed for every repo. It ships **disabled** (`lens.enabled: false`): a four-run rename benchmark found the model never calls the LSP tools (they start lazy-inactive), while warmup and the read-before-edit guard added 38-79s and 23-96k tokens per task. Re-enable per session with `/lens-toggle`, or globally by dropping `lens.enabled` from the base. When on, language servers follow each project's languages: Dart uses the Flutter SDK's `dart language-server` from PATH, TypeScript gets `typescript-language-server`, which pi-lens installs once Pi trusts the project. Its global config `~/.pi-lens/config.json` is merged from `agents/.pi/pi-lens.base.json` under the user's file, the same merge-under-live pattern. The tracked stance is the smoke-tested `cfg-active` optimum for when lens is on: `tools.lazy: false` (LSP/ast-grep tools callable from turn one, no activation loader step), `readGuard.enabled: false` (no edit-without-read blocks on grep-first bulk work), `tests.enabled: false` (no on-write test runner duplicating the repo's own gates), `contextInjection.requirePreExistingFixes: false` (the orientation demands fixes only for errors the agent's own edits introduce, not legacy debt), and read-only mutation control (the `typos` spell server off; format, autofix and actionable-warnings autofix disabled) so pi-lens reports findings but never writes files outside the agent's own tools. A repo overrides any of it in its own `.pi-lens.json`, field by field; the installer writes no project files.
- No credentials are written. Authorise a provider inside Pi with `/login`, or export `MINIMAX_API_KEY` and let Pi read it from the environment; `auth.json` is never touched.
- The `agent-runtime` MCP server is registered in `~/.pi/agent/mcp.json`, the file Pi reads at startup: the runtime's own server path, `AGENT_RUNTIME_DISPATCH=1`, `exposure: deferred` with `report` direct, a `description` naming `spawn`, `wait` and `stop`, a 600 s timeout. Every other server in that file stays, the previous file is backed up before it changes, and a rerun changes nothing.
- Pi has no permission prompts, so the tool list is not what authorizes a Pi lead. The server refuses what the host policy in `~/.config/agent-runtime/hosts.json` does not allow; the installer reports that policy and never writes it. The runtime writes the same entry itself before it starts a Pi worker, so the path always names the running runtime.

`./install.sh --pi-only` links the skills and sets Pi up without touching Claude Code or Codex.

### Local extensions

Keep standalone Pi extensions in [`agents/.pi/extensions/`](agents/.pi/extensions/). The installer copies the `.ts` files to `~/.pi/agent/extensions/` (or `$PI_CODING_AGENT_DIR/extensions/`). Run `/reload` in Pi after installing or updating them.

In **Herdr Desktop** with `herdr-app` on `PATH`, `/fork-tab` copies the active conversation branch into a new tab in the same space. To fork from an earlier response, select it with Pi’s `/tree` first. The original session stays open, and both tabs share the same Git checkout.

The permission system asks before any `xargs` command, whatever the `bash` rules say. `xargs-dart-flutter` answers that prompt for `… | xargs flutter test` and `… | xargs dart format`, and for `flutter analyze` and `dart analyze|test|fix`, when the inner command is allowed on its own. It is the `authorizerChain` link in `permission-system.base.json`. Other `xargs` commands still prompt.

`timeout N <cmd>` already runs under `<cmd>`'s own rule, but the permission system cannot see inside `timeout N bash -c '…'` and asks. `timeout-shell` answers that prompt when the payload is a plain sequence split on `&&`, `||`, `;` and `|`, every command in it would be allowed on its own, and every word passes the `path` and `external_directory` rules. A payload with a forbidden command (`git push --force`, `rm -rf`, `xargs`, a nested `bash -c`), a protected path (`.env`, `~/.ssh`), an expansion, a redirect or a glob still prompts.

`app_nextjs_vitest` is available to Pi and Codemode in the trusted `~/developer/kalios/app-nextjs` checkout and its registered Git worktrees. It runs API unit tests with two or three workers. In `~/developer/kalios/app-flutter` and its registered Git worktrees, `app_flutter_test` runs selected `test/*_test.dart` files and `app_dart_format` formats Dart files under `lib/`, `test/`, or `tool/`. These tools take explicit local file paths and use the normal Bash permission gate; they do not grant new `xargs` exceptions.

### TLDR mode

`/tldr` ends every answer of the current session with a colored 80/20: the 20% that carries most of its value, as Result, Next, Decide, Watch Out and Git, each shown only when there is something to say. It is off in every new session, `/tldr` toggles it, and `/tldr on` or `/tldr off` sets it. It works in Claude Code ([mod](agents/.claude/mods/tldr/), loaded through `CLAUDE_CODE_PLUGIN_DIRS`; the card is drawn in the terminal only) and in Pi ([extension](agents/.pi/extensions/tldr.ts)). Check the mod with `claude plugin test agents/.claude/mods/tldr`.

### Model profiles

```sh
pi-profile list
pi-profile use gpt
pi-profile rollback
```

Run `bin/bin/pi-profile` from the checkout if `~/bin` is outside your `PATH`. The built-in [GPT profile](agents/.pi/profiles/gpt.json) uses GPT-6.2 Sol at medium for Pi startup and implementation, GPT-6.1 Terra at medium for planning and the medium class, and GPT-6.2 Sol at high for review.

Copy the GPT JSON to `~/.config/pi-profile/profiles/<name>.json` and edit the four `model` and `effort` pairs. A same-named user profile takes precedence. Run `pi-profile use <name>` again to apply edits. Set `XDG_CONFIG_HOME` to change the user profile directory.

The switcher updates Pi's `settings.json` and `AGENTS.md` under `$PI_CODING_AGENT_DIR` (default `~/.pi/agent`), plus `~/.config/orchestrate/routes-pi.json`. It retains unrelated settings and existing small and large routes. If either route is missing, it uses the corresponding Pi model from the shared instructions. Pi project settings and explicit Orchestrator route selections can take precedence. Open a new Pi session and start a new Orchestrator run to pick up the defaults.

The first switch saves the original files in `~/.local/state/pi-profile/state.json` under mode `0600`. Set `XDG_STATE_HOME` to change the state directory. Rollback restores the original file contents, modes and symlinks, including replacing edits made to those files since the first switch. For a symlink, the switcher replaces the link itself and leaves its target intact, then reinstates the link on rollback.

### Manual checks

These need the real machine and an authorised provider, so they are not covered by the automated tests. The requirements they cover live in [`docs/specs/agent-environments.md`](docs/specs/agent-environments.md); what the last run found is recorded in [`docs/verification/pi-bootstrap.md`](docs/verification/pi-bootstrap.md), [`docs/verification/pi-rtk.md`](docs/verification/pi-rtk.md) and [`docs/verification/pi-web-search.md`](docs/verification/pi-web-search.md).

- [ ] `pi --version` reports the installed Pi.
- [ ] `pi auth check --provider minimax --model MiniMax-M3.1-Flash` reports the credential as resolved.
- [ ] `/login` (or `MINIMAX_API_KEY`) authorises MiniMax and `/model` selects `MiniMax-M3.1-Flash` with low reasoning.
- [ ] `/skill:start-planning` loads the skill from `~/.agents/skills/start-planning`.
- [ ] A bounded code edit in a disposable worktree finishes without the model repeating the same tool call.
- [ ] `pi mcp list` shows the `agent-runtime` server with its tools.
- [ ] `rtk --version` reports the binary Pi rewrites commands through, and `pi -p "run git status"` prints rtk's compact output.
- [ ] `pi list` shows `npm:pi-web-search-lite`, and a search returns Exa results.

The last two are automated behind a flag, so a new machine can repeat them instead of guessing: `PI_LIVE=1 python3 -B -m unittest discover -s tests -p test_pi_acceptance.py`.

## Tests and CI

```sh
python3 -B -m unittest discover -s tests
```

The tests are contracts between this repo and what it consumes: the Codex wiring and Claude settings that load the runtime, the implementer agents' tool lists, the `codex()` wrapper, and `install.sh` run against a temporary `HOME` (skills linking and migration, config merge with and without an overlay, and the Pi bootstrap: additive settings, skill discovery, secret safety and no runtime MCP in Pi). Set `AGENT_RUNTIME_SRC` to a local `agent-runtime` checkout to also run the tests that launch the real server. CI runs these, `shellcheck` on `install.sh` and `bin/`, and a `stow -n` dry run on macOS.

## Layout

```
dotfiles/
├── agents/      # Claude Code, Codex and Pi config, agents, status line
├── bin/         # scripts on PATH via ~/bin
├── scripts/     # merge-config.py
├── tests/       # contract and installer tests
├── git/ zsh/ nvim/ mise/ gh/ ghostty/ herdr/ fzf/ yazi/ slack/
├── Brewfile     # brew bundle
└── install.sh
```

## License

[MIT](LICENSE)

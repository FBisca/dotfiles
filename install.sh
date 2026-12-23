#!/bin/bash
# Install the dotfiles: link skills, wire the agent runtime, generate agent config, stow the rest.
#
# Usage: ./install.sh [--no-stow] [--upstream] [--pi-only] [-h]
#   --no-stow    skip GNU Stow (skills, runtime and generated config still run)
#   --upstream   also reinstall the upstream skills agent-skills does not carry
#   --pi-only    only link the skills and set up Pi; leave Claude Code and Codex alone
#
# Environment (all optional):
#   AGENT_SKILLS_DIR   agent-skills checkout      (default ~/developer/agent-skills, cloned if missing)
#   AGENT_RUNTIME_DIR  agent-runtime checkout     (default ~/developer/agent-runtime, cloned if missing)
#   DOTFILES_PRIVATE   private config overlay dir (default ~/.config/dotfiles-private)
#   AGENT_SKILLS_REPO / AGENT_RUNTIME_REPO   clone URLs
#
# Safe to re-run. Never deletes user data: replaced files are backed up, skill state is moved.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

AGENT_SKILLS_DIR="${AGENT_SKILLS_DIR:-$HOME/developer/agent-skills}"
AGENT_RUNTIME_DIR="${AGENT_RUNTIME_DIR:-$HOME/developer/agent-runtime}"
DOTFILES_PRIVATE="${DOTFILES_PRIVATE:-$HOME/.config/dotfiles-private}"
AGENT_SKILLS_REPO="${AGENT_SKILLS_REPO:-https://github.com/FBisca/agent-skills.git}"
AGENT_RUNTIME_REPO="${AGENT_RUNTIME_REPO:-https://github.com/FBisca/agent-runtime.git}"
LEGACY_CLAUDE_OVERLAY="$HOME/.claude/private-overlay/settings.overlay.json"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

info() { printf '%b[INFO]%b %s\n' "$BLUE" "$NC" "$1"; }
ok() { printf '%b[OK]%b %s\n' "$GREEN" "$NC" "$1"; }
warn() { printf '%b[WARN]%b %s\n' "$YELLOW" "$NC" "$1" >&2; }
die() { printf '%b[ERROR]%b %s\n' "$RED" "$NC" "$1" >&2; exit 1; }

DO_STOW=1
DO_UPSTREAM=0
DO_PI_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --no-stow) DO_STOW=0 ;;
    --upstream) DO_UPSTREAM=1 ;;
    --pi-only) DO_PI_ONLY=1 ;;
    -h | --help) sed -n '2,16p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) die "unknown option: $arg (see --help)" ;;
  esac
done

[[ -f README.md && -e .git ]] || die "run this script from the dotfiles checkout"
command -v git >/dev/null 2>&1 || die "git is required"
command -v python3 >/dev/null 2>&1 || die "python3 (3.11+) is required"

clone_if_missing() { # dir url
  [[ -d "$1" ]] && return 0
  info "cloning $2 into $1"
  mkdir -p "$(dirname "$1")"
  git clone --quiet "$2" "$1" || die "could not clone $2"
}

# --- skills -----------------------------------------------------------------
# ~/.claude/skills and ~/.agents/skills are real directories, so `npx skills add` and the
# claude.ai synced skills never write into a repo. Each skill from agent-skills
# is a symlink into them.

resolve_dir() { # symlink -> physical directory it points to (empty when dangling)
  local target
  target="$(readlink "$1")"
  [[ "$target" == /* ]] || target="$(dirname "$1")/$target"
  if [[ -d "$target" ]]; then (cd "$target" && pwd -P); fi
  return 0
}

SKILL_SRCS=()
collect_skill_sources() {
  local dir
  [[ -d "$AGENT_SKILLS_DIR/skills" ]] || return 0
  for dir in "$AGENT_SKILLS_DIR"/skills/*/; do
    if [[ -d "$dir" ]]; then SKILL_SRCS+=("${dir%/}"); fi
  done
}

is_managed() { # name
  local src
  for src in ${SKILL_SRCS[@]+"${SKILL_SRCS[@]}"}; do
    [[ "$(basename "$src")" == "$1" ]] && return 0
  done
  return 1
}

has_content() { # dir: anything beyond .DS_Store and __pycache__ files?
  [[ -n "$(find "$1" -type f ! -name .DS_Store ! -path '*/__pycache__/*' -print -quit)" ]]
}

# Move what a former skills directory held into the new real ones: claude.ai's synced/ stays
# with Claude, everything else (npx installs) goes to ~/.agents/skills. Skills this setup manages
# are left behind, since they are re-linked from their repos. Directories with nothing but
# .DS_Store or __pycache__ are not skills and are skipped.
salvage() { # old_dir claude_dir agents_dir
  local entry name
  [[ -d "$1" ]] || return 0
  for entry in "$1"/*; do
    [[ -e "$entry" && ! -L "$entry" ]] || continue
    name="$(basename "$entry")"
    is_managed "$name" && continue
    if [[ -d "$entry" && "$name" != synced ]] && ! has_content "$entry"; then continue; fi
    if [[ "$name" == synced ]]; then
      [[ -e "$2/synced" ]] || mv "$entry" "$2/synced"
    elif [[ ! -e "$3/$name" ]]; then
      mv "$entry" "$3/$name"
    else
      warn "kept $entry: $3/$name already exists"
    fi
  done
}

link_skill() { # src dest_dir
  local name target
  name="$(basename "$1")"
  target="$2/$name"
  if [[ -L "$target" ]]; then
    ln -sfn "$1" "$target"
  elif [[ -e "$target" ]]; then
    warn "skipped $name: a real entry already exists in $2"
  else
    ln -s "$1" "$target"
  fi
}

# What salvage left in a former skills directory (stale copies of managed skills, ignored
# build leftovers such as node_modules) moves to a timestamped backup, never deleted. That
# also keeps the old checkout directory free of anything Stow could trip over.
backup_leftovers() { # old_dir...
  local old entry backup
  backup="$HOME/.dotfiles-backup/skills-$(date +%Y%m%d%H%M%S)"
  for old in "$@"; do
    [[ -d "$old" ]] || continue
    for entry in "$old"/*; do
      [[ -e "$entry" && ! -L "$entry" ]] || continue
      mkdir -p "$backup"
      mv "$entry" "$backup/$(basename "$entry")"
      info "moved leftover $entry to $backup"
    done
  done
}

setup_skills() {
  local claude="$HOME/.claude/skills" agents="$HOME/.agents/skills"
  local olds=() dir old src entry name
  mkdir -p "$HOME/.claude" "$HOME/.agents"
  collect_skill_sources

  for dir in "$claude" "$agents"; do
    if [[ -L "$dir" ]]; then
      old="$(resolve_dir "$dir")"
      if [[ -n "$old" ]]; then olds+=("$old"); fi
      rm "$dir"
    fi
    mkdir -p "$dir"
  done
  # A dangling link means the old layout is already gone from the checkout; synced/ lives on there.
  olds+=("$ROOT/agents/.agents/skills")
  for old in "${olds[@]}"; do
    salvage "$old" "$claude" "$agents"
  done
  backup_leftovers "${olds[@]}"

  for dir in "$claude" "$agents"; do
    for entry in "$dir"/*; do # drop links whose skill has been removed
      if [[ -L "$entry" && ! -e "$entry" ]]; then rm "$entry"; fi
    done
    for src in ${SKILL_SRCS[@]+"${SKILL_SRCS[@]}"}; do
      link_skill "$src" "$dir"
    done
  done
  for entry in "$agents"/*; do # skills installed into ~/.agents (npx) are visible to Claude too
    name="$(basename "$entry")"
    if [[ -d "$entry" && ! -e "$claude/$name" && ! -L "$claude/$name" ]]; then
      ln -s "$entry" "$claude/$name"
    fi
  done
  ok "skills linked into $claude and $agents (${#SKILL_SRCS[@]} from agent-skills)"

  if [[ "$DO_UPSTREAM" -eq 1 ]]; then
    [[ -x "$AGENT_SKILLS_DIR/scripts/install-upstream.sh" ]] || die "no install-upstream.sh in $AGENT_SKILLS_DIR"
    info "installing upstream skills"
    "$AGENT_SKILLS_DIR/scripts/install-upstream.sh"
  fi
}

# --- agent runtime ------------------------------------------------------------
# The Herdr workbench mod runs `agent-orchestrator` by bare name, not through a shell, so it must be a real
# file on PATH. It lives in the checkout's uv environment; that .venv/bin never goes on PATH itself, or its
# python, pytest and ruff would shadow the machine's.
link_orchestrator() {
  local engine="$AGENT_RUNTIME_DIR/.venv/bin/agent-orchestrator"
  if [[ ! -x "$engine" && -f "$AGENT_RUNTIME_DIR/pyproject.toml" ]] && command -v uv >/dev/null 2>&1; then
    (cd "$AGENT_RUNTIME_DIR" && uv sync --frozen --all-packages >/dev/null 2>&1) || warn "uv sync failed in $AGENT_RUNTIME_DIR"
  fi
  if [[ -x "$engine" ]]; then
    ln -sfn "$engine" "$HOME/.local/bin/agent-orchestrator"
    ok "agent-orchestrator linked into $HOME/.local/bin"
  else
    warn "agent-orchestrator not linked: run uv sync --frozen --all-packages in $AGENT_RUNTIME_DIR, then this installer again"
  fi
}

setup_runtime() {
  clone_if_missing "$AGENT_RUNTIME_DIR" "$AGENT_RUNTIME_REPO"
  [[ -x "$AGENT_RUNTIME_DIR/install.sh" ]] || die "$AGENT_RUNTIME_DIR/install.sh not found"
  BIN_DIR="$HOME/.local/bin" "$AGENT_RUNTIME_DIR/install.sh" >/dev/null
  ok "agent-runtime shims linked into $HOME/.local/bin"
  link_orchestrator
  # Claude only registers a directory marketplace on an explicit add; settings alone are not enough.
  if command -v claude >/dev/null 2>&1 && [[ -d "$HOME/.claude/plugins" ]] && ! claude plugin list 2>/dev/null | grep -q 'agent-runtime@agent-runtime'; then
    claude plugin marketplace add "$AGENT_RUNTIME_DIR" >/dev/null 2>&1 || warn "could not add the agent-runtime marketplace"
    if claude plugin install agent-runtime@agent-runtime >/dev/null 2>&1; then
      ok "agent-runtime plugin installed"
    else
      warn "install it once with: claude plugin install agent-runtime@agent-runtime"
    fi
  fi
}

# --- rastro MCP -----------------------------------------------------------------
# Claude Code keeps user-scope MCP servers in ~/.claude.json, which is not generated here,
# so register rastro there once. Codex gets it from config.base.toml.
# shellcheck disable=SC2016 # $HOME expands when the server starts, not here
RASTRO_MCP='exec "$HOME/.cargo/bin/rastro" mcp'

setup_rastro() {
  if [[ ! -x "$HOME/.cargo/bin/rastro" ]]; then
    info "rastro not installed; its MCP entries wait for: cargo install --locked --path crates/rastro-cli"
    return 0
  fi
  command -v claude >/dev/null 2>&1 || return 0
  claude mcp get rastro >/dev/null 2>&1 && return 0
  if claude mcp add --scope user rastro -- sh -c "$RASTRO_MCP" >/dev/null 2>&1; then
    ok "rastro MCP server registered for Claude Code"
  else
    warn "register it once with: claude mcp add --scope user rastro -- sh -c '$RASTRO_MCP'"
  fi
}

# --- generated config -----------------------------------------------------------
# Tables the tools write into their own live config at runtime. They are carried over from
# the live file (live wins, base and overlay entries it lacks stay), so re-running the
# installer never reverts them: Codex's trusted hook hashes, project trust, model notices
# and plugin state; Claude's enabled plugins, marketplaces and "always allow" permissions.
CODEX_RUNTIME_KEYS="projects hooks.state notice tui plugins marketplaces"
CLAUDE_RUNTIME_KEYS="enabledPlugins extraKnownMarketplaces permissions"

# Live settings are base + private overlay, deep-merged by scripts/merge-config.py (arrays
# concatenate). The result replaces the live file atomically, so it is never half-written.
generate_config() { # kind base live keep_paths overlay...
  local kind="$1" base="$2" live="$3" keep="$4" new path args=()
  shift 4
  mkdir -p "$(dirname "$live")"
  new="$live.new.$$"
  # Runtime-written state in a regular live file wins for the paths in $keep.
  if [[ -f "$live" && ! -L "$live" ]]; then
    args+=(--live "$live")
    for path in $keep; do args+=(--keep "$path"); done
  fi
  python3 "$ROOT/scripts/merge-config.py" "$kind" "$new" "$base" "$@" ${args[@]+"${args[@]}"} || {
    rm -f "$new"
    die "could not generate $live; it was left untouched"
  }
  if [[ -e "$live" ]] && ! cmp -s "$live" "$new"; then
    cp -L "$live" "$live.bak-$(date +%Y%m%d%H%M%S)"
    warn "$live differed from the generated file; previous copy saved as $live.bak-*"
  fi
  mv -f "$new" "$live" # replaces a symlink to the old tracked file without touching its target
  ok "generated $live"
}

setup_config() {
  local overlay=()
  if [[ -f "$DOTFILES_PRIVATE/claude-settings.json" ]]; then
    overlay=("$DOTFILES_PRIVATE/claude-settings.json")
  elif [[ -f "$LEGACY_CLAUDE_OVERLAY" ]]; then
    overlay=("$LEGACY_CLAUDE_OVERLAY")
  fi
  generate_config json "$ROOT/agents/.claude/settings.base.json" "$HOME/.claude/settings.json" \
    "$CLAUDE_RUNTIME_KEYS" ${overlay[@]+"${overlay[@]}"}

  overlay=()
  if [[ -f "$DOTFILES_PRIVATE/codex-config.toml" ]]; then overlay=("$DOTFILES_PRIVATE/codex-config.toml"); fi
  generate_config toml "$ROOT/agents/.codex/config.base.toml" "$HOME/.codex/config.toml" \
    "$CODEX_RUNTIME_KEYS" ${overlay[@]+"${overlay[@]}"}
}

# --- pi -----------------------------------------------------------------------------
# Pi (https://pi.dev) is a standalone harness. Its own installer owns the binary; this
# installer only manages the user's Pi preferences and never writes credentials: keys
# stay in Pi's auth.json, in the environment (Pi reads MINIMAX_API_KEY and friends) or
# in the private overlay, never in a tracked file. The skills are not copied: Pi
# discovers the symlinks in ~/.agents/skills that setup_skills already links.
PI_AGENT_DIR="${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}"
PI_SKILL_DIR="$HOME/.agents/skills"
PI_BASE_SETTINGS="$ROOT/agents/.pi/settings.base.json"
PI_AGENTS_MD="$ROOT/agents/.pi/AGENTS.md"
PI_WEB_SEARCH_CONFIG="$ROOT/agents/.pi/pi-web-search-lite.config.json"
PI_STARLINE_CONFIG="$ROOT/agents/.pi/starline.base.json"
PI_LOCAL_EXTENSIONS="$ROOT/agents/.pi/extensions"
PI_RTK_CONFIG="$ROOT/agents/.pi/rtk-optimizer.base.json"
PI_OLLAMA_CLOUD_CONFIG="$ROOT/agents/.pi/ollama-cloud.base.json"
PI_PERMISSION_CONFIG="$ROOT/agents/.pi/permission-system.base.json"
PI_LENS_CONFIG="$ROOT/agents/.pi/pi-lens.base.json"
PI_REQUIRED_SKILLS=(start-planning grilling)

# Pi's settings.json is the user's own file: base and private overlay are merged under
# it, so anything Pi or the user wrote there survives. A file that is not valid JSON is
# backed up and left alone rather than replaced.
setup_pi_settings() { # agent_dir
  local agent_dir="$1"
  local live="$agent_dir/settings.json"
  local private_overlay="$DOTFILES_PRIVATE/pi-settings.json"
  local new="$live.new.$$"
  local args=(json "$new" "$PI_BASE_SETTINGS")
  [[ -f "$private_overlay" ]] && args+=("$private_overlay")
  if [[ -e "$live" ]]; then
    if ! python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$live" 2>/dev/null; then
      cp -L "$live" "$live.bak-$(date +%Y%m%d%H%M%S)" 2>/dev/null || true
      warn "$live is not valid JSON; left untouched (previous copy saved as $live.bak-*)"
      return 0
    fi
    args+=("$live")
  fi
  if ! python3 "$ROOT/scripts/merge-config.py" "${args[@]}"; then
    rm -f "$new"
    warn "could not generate $live; it was left untouched"
    return 0
  fi
  if [[ -f "$live" ]] && ! cmp -s "$live" "$new"; then
    cp -L "$live" "$live.bak-$(date +%Y%m%d%H%M%S)"
    warn "$live changed; the previous copy was saved as $live.bak-*"
  fi
  mv -f "$new" "$live" # replaces a symlink to an old file without touching its target
  ok "Pi settings ready at $live"
}

# Pi reads user instructions only from <agent dir>/AGENTS.md and the cwd's ancestors;
# it never reads ~/.agents/AGENTS.md and does not expand Claude-style @imports. So the
# live file is generated from the shared rules, Pi-only section and active Pi
# profile. Drop the dangling @RTK.md import. Back up a differing file.
setup_pi_instructions() { # agent_dir
  local live="$1/AGENTS.md"
  local shared="$ROOT/agents/.agents/AGENTS.md"
  local new="$live.new.$$"
  if [[ ! -f "$shared" || ! -f "$PI_AGENTS_MD" ]]; then
    warn "tracked instructions missing ($shared or $PI_AGENTS_MD); Pi instructions left untouched"
    return 0
  fi
  if ! PI_CODING_AGENT_DIR="$1" python3 "$ROOT/scripts/pi-profile.py" render-instructions > "$new"; then
    rm -f "$new"
    warn "could not generate $live; it was left untouched"
    return 0
  fi
  if [[ -f "$live" ]] && ! cmp -s "$live" "$new"; then
    cp -L "$live" "$live.bak-$(date +%Y%m%d%H%M%S)"
    warn "$live changed; the previous copy was saved as $live.bak-*"
  fi
  mv -f "$new" "$live" # replaces a symlink without touching its target
  ok "Pi instructions ready at $live (global rules + Pi section)"
}

# Pi's web search extension (npm:pi-web-search-lite) reads one JSON file of its own:
# <pi agent dir>/pi-web-search-lite/config.json. The tracked base holds the defaults and is
# merged under the user's file, the same way Pi's own settings are: what the user chose wins
# and a rerun takes nothing back. The search key is never written here, the extension reads
# it from the environment.
setup_pi_web_search() { # agent_dir
  local agent_dir="$1"
  local dir="$agent_dir/pi-web-search-lite"
  local live="$dir/config.json"
  local new="$live.new.$$"
  local args=(json "$new" "$PI_WEB_SEARCH_CONFIG")
  if [[ ! -f "$PI_WEB_SEARCH_CONFIG" ]]; then
    warn "no tracked web search config at $PI_WEB_SEARCH_CONFIG; nothing was written"
    return 0
  fi
  mkdir -p "$dir" || { warn "could not create $dir; the web search config was not written"; return 0; }
  if [[ -e "$live" ]]; then
    if ! python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$live" 2>/dev/null; then
      cp -L "$live" "$live.bak-$(date +%Y%m%d%H%M%S)" 2>/dev/null || true
      warn "$live is not valid JSON; left untouched (previous copy saved as $live.bak-*)"
      return 0
    fi
    args+=("$live")
  fi
  if ! python3 "$ROOT/scripts/merge-config.py" "${args[@]}"; then
    rm -f "$new"
    warn "could not generate $live; it was left untouched"
    return 0
  fi
  if [[ -f "$live" ]] && ! cmp -s "$live" "$new"; then
    cp -L "$live" "$live.bak-$(date +%Y%m%d%H%M%S)"
    warn "$live changed; the previous copy was saved as $live.bak-*"
  fi
  mv -f "$new" "$live"
  ok "Pi web search config ready at $live"
}

# Starline (npm:pi-starline) reads <pi agent dir>/starline.json. The tracked base holds the
# Atom One Dark pill palette and layout; merged under the live file so /starline tweaks win.
setup_pi_starline() { # agent_dir
  local live="$1/starline.json"
  local new="$live.new.$$"
  local args=(json "$new" "$PI_STARLINE_CONFIG")
  if [[ ! -f "$PI_STARLINE_CONFIG" ]]; then
    warn "no tracked starline config at $PI_STARLINE_CONFIG; nothing was written"
    return 0
  fi
  if [[ -e "$live" ]]; then
    if ! python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$live" 2>/dev/null; then
      cp -L "$live" "$live.bak-$(date +%Y%m%d%H%M%S)" 2>/dev/null || true
      warn "$live is not valid JSON; left untouched (previous copy saved as $live.bak-*)"
      return 0
    fi
    args+=("$live")
  fi
  if ! python3 "$ROOT/scripts/merge-config.py" "${args[@]}"; then
    rm -f "$new"
    warn "could not generate $live; it was left untouched"
    return 0
  fi
  if [[ -f "$live" ]] && ! cmp -s "$live" "$new"; then
    cp -L "$live" "$live.bak-$(date +%Y%m%d%H%M%S)"
    warn "$live changed; the previous copy was saved as $live.bak-*"
  fi
  mv -f "$new" "$live"
  ok "Pi starline config ready at $live"
}

# Pi auto-discovers these standalone extensions. Don't keep .ts backups in the live
# directory, since Pi would load them as extensions.
setup_pi_local_extensions() { # agent_dir
  local dir="$1/extensions" source live new
  mkdir -p "$dir" || { warn "could not create $dir; local Pi extensions were not installed"; return 0; }
  for source in "$PI_LOCAL_EXTENSIONS/"*.ts; do
    [[ -f "$source" ]] || continue
    live="$dir/${source##*/}"
    new="$live.new.$$"
    if [[ -f "$live" ]] && cmp -s "$source" "$live"; then
      continue
    fi
    if ! cp "$source" "$new" || ! mv -f "$new" "$live"; then
      rm -f "$new"
      warn "could not install $live"
      continue
    fi
    ok "Pi extension ready at $live"
  done
}

# The agent-runtime extension is what delivers the runtime's wakes to an idle Pi lead and
# keeps a lead's turn open while its team works. It is linked, not copied, so the checkout's
# changes reach Pi at its next start. Anything else at the link's place is the user's.
setup_pi_runtime_extension() { # agent_dir
  local source="$AGENT_RUNTIME_DIR/extensions/agent-runtime"
  local live="$1/extensions/agent-runtime"
  if [[ ! -f "$source/index.js" ]]; then
    warn "Pi has no agent-runtime Pi extension: none at $source; Pi leads get no wakes"
    return 0
  fi
  if [[ -e "$live" && ! -L "$live" ]]; then
    warn "$live is not a link to the runtime; left alone, so Pi may load an old agent-runtime Pi extension"
    return 0
  fi
  if ! { mkdir -p "$1/extensions" && ln -sfn "$source" "$live"; }; then
    warn "could not link $live; Pi leads get no wakes"
    return 0
  fi
  ok "agent-runtime Pi extension linked at $live"
}

# The RTK optimizer, Ollama Cloud and permission-system extensions each read one JSON file
# of their own: <pi agent dir>/extensions/pi-rtk-optimizer/config.json,
# <pi agent dir>/ollama-cloud.json and <pi agent dir>/extensions/pi-permission-system/config.json.
# pi-lens reads its global config outside the agent dir, at ~/.pi-lens/config.json.
# Tracked bases hold the defaults, merged under the user's live file the same way Pi's own
# settings are: what the user chose wins, a rerun takes nothing back, and a file that is not
# valid JSON is backed up and left alone. Neither base holds a credential: the Ollama key
# stays in Pi's auth.json or the environment, and rtk has none.
setup_pi_extension_json() { # base live
  local base="$1" live="$2" new="$2.new.$$"
  if [[ ! -f "$base" ]]; then
    warn "no tracked base at $base; $live left untouched"
    return 0
  fi
  mkdir -p "$(dirname "$live")" || { warn "could not create $(dirname "$live"); $live left untouched"; return 0; }
  local args=(json "$new" "$base")
  if [[ -e "$live" ]]; then
    if ! python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$live" 2>/dev/null; then
      cp -L "$live" "$live.bak-$(date +%Y%m%d%H%M%S)" 2>/dev/null || true
      warn "$live is not valid JSON; left untouched (previous copy saved as $live.bak-*)"
      return 0
    fi
    args+=("$live")
  fi
  if ! python3 "$ROOT/scripts/merge-config.py" "${args[@]}"; then
    rm -f "$new"
    warn "could not generate $live; it was left untouched"
    return 0
  fi
  if [[ -f "$live" ]] && ! cmp -s "$live" "$new"; then
    cp -L "$live" "$live.bak-$(date +%Y%m%d%H%M%S)"
    warn "$live changed; the previous copy was saved as $live.bak-*"
  fi
  mv -f "$new" "$live"
  ok "Pi config ready at $live"
}

# The search key is a prerequisite the user holds: the extension reads EXA_API_KEY from the
# environment. The installer reports whether it is there and never prints or writes it.
report_pi_web_search_key() {
  if [[ -n "${EXA_API_KEY:-}" ]]; then
    ok "Pi web search key: EXA_API_KEY is set in the environment"
  else
    warn "EXA_API_KEY is not in the environment; Pi's web search needs it (it lives in your zsh secrets, exported)"
  fi
}

# What Pi will find when it starts, and what it will not: a missing skill is reported
# as a missing prerequisite, never invented here.
report_pi_skills() {
  local entry name count=0
  if [[ ! -d "$PI_SKILL_DIR" ]]; then
    warn "no $PI_SKILL_DIR directory; Pi finds no managed skills"
    return 0
  fi
  for entry in "$PI_SKILL_DIR"/*; do
    [[ -d "$entry" ]] && count=$((count + 1))
  done
  ok "Pi discovers $count skill(s) in $PI_SKILL_DIR"
  for name in "${PI_REQUIRED_SKILLS[@]}"; do
    if [[ -f "$PI_SKILL_DIR/$name/SKILL.md" ]]; then
      ok "Pi skill ready: $name"
    else
      warn "missing Pi skill prerequisite: $name (not installed here; it lives in agent-skills)"
    fi
  done
}

# Pi's RTK optimizer (npm:pi-rtk-optimizer) rewrites every bash command through the
# rtk binary, which prints the compact form of git, build and test output. The package is
# declared in the tracked base settings, so Pi installs it at its next start; the binary
# itself is a prerequisite this installer never installs. It is detected and reported, and
# every command still runs unchanged when it is missing.
report_pi_rtk() {
  local rtk_bin packages
  rtk_bin="$(command -v rtk 2>/dev/null || true)"
  if [[ -z "$rtk_bin" ]]; then
    warn "rtk not installed; Pi's RTK optimizer stays idle until: brew install rtk"
  else
    ok "rtk found at $rtk_bin ($("$rtk_bin" --version 2>/dev/null || echo 'version unknown'))"
  fi
  packages="$(python3 -c 'import json,sys; print(", ".join(json.load(open(sys.argv[1])).get("packages", [])))' \
    "$PI_BASE_SETTINGS" 2>/dev/null || true)"
  [[ -n "$packages" ]] && info "Pi installs these packages at its next start: $packages"
  return 0
}

# Pi reaches the agent-runtime server through its own user-level mcp.json, the file Pi
# reads when it starts. The server authorizes what a Pi lead may do (the pi host in
# ~/.config/agent-runtime/hosts.json), so registering it here grants nothing: the policy
# stays with the runtime. The runtime owns the path in the entry and rewrites it to its
# own checkout before it starts a Pi worker, so the two writers agree on the shape.
install_pi_mcp() { # agent_dir
  local agent_dir="$1"
  local mcp="$agent_dir/mcp.json"
  local server=""
  if [[ -f "$AGENT_RUNTIME_DIR/server/mcp_server.py" ]]; then
    server="$AGENT_RUNTIME_DIR/server/mcp_server.py"
  elif [[ -x "$HOME/.local/bin/agent-runtime-mcp" ]]; then
    server="$HOME/.local/bin/agent-runtime-mcp"
  else
    warn "Pi has no agent-runtime MCP server: no runtime at $AGENT_RUNTIME_DIR and no agent-runtime-mcp shim in $HOME/.local/bin"
    return 0
  fi
  mkdir -p "$agent_dir" || { warn "could not create $agent_dir; the MCP server was not registered"; return 0; }
  if [[ -f "$mcp" ]] && ! python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$mcp" 2>/dev/null; then
    cp -L "$mcp" "$mcp.bak-$(date +%Y%m%d%H%M%S)" 2>/dev/null || true
    warn "$mcp is not valid JSON; left untouched (previous copy saved as $mcp.bak-*)"
    return 0
  fi
  local action
  if ! action=$(python3 - "$mcp" "$server" "$mcp.bak-$(date +%Y%m%d%H%M%S)" <<'PY'
import json
import os
import shutil
import sys
import tempfile

path, server, backup = sys.argv[1], sys.argv[2], sys.argv[3]
# The runtime's own entry: its own server path, the durable dispatch store, its tools deferred
# so Pi's tool_search finds them (it skips a tool already declared), and report declared so a
# worker never has to find it first. agent-runtime's pi_mcp.entry() writes the same.
entry = {"command": "python3", "args": [server]} if server.endswith(".py") else {"command": server, "args": []}
entry["env"] = {"AGENT_RUNTIME_DISPATCH": "1"}
entry["exposure"] = "deferred"
entry["toolExposure"] = {"report": "direct"}
entry["description"] = "Start, wait for and stop worker agents (Claude, Codex, Pi): spawn, wait, status, stop, report"
entry["timeout"] = 600

data = {}
if os.path.exists(path):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
servers = data.get("mcpServers")
if not isinstance(servers, dict):
    servers = {}
current = servers.get("agent-runtime")
if current == entry:
    print("unchanged")
    raise SystemExit(0)
servers["agent-runtime"] = entry
data["mcpServers"] = servers
if os.path.exists(path):
    shutil.copyfile(path, backup)
handle, temporary = tempfile.mkstemp(prefix=".mcp-", dir=os.path.dirname(path))
with os.fdopen(handle, "w", encoding="utf-8") as stream:
    stream.write(json.dumps(data, indent=2) + "\n")
os.replace(temporary, path)
print("added" if current is None else "updated")
PY
  ); then
    action="failed"
  fi
  case "$action" in
    unchanged) ok "Pi's agent-runtime MCP server is already registered in $mcp" ;;
    added) ok "Pi's agent-runtime MCP server is registered in $mcp" ;;
    updated) ok "Pi's agent-runtime MCP server in $mcp now names this runtime" ;;
    *) warn "could not register the agent-runtime MCP server in $mcp; it was left as it was" ;;
  esac
}

# A Pi lead's mutating tools are authorized by the host policy, not by the tool list: Pi
# ships no permission prompt and no hook, so the server refuses what the policy does not
# allow. The policy is the operator's file; the installer reports it and never writes it.
report_pi_host_policy() {
  local hosts="$HOME/.config/agent-runtime/hosts.json"
  if [[ -f "$hosts" ]] && python3 -c 'import json,sys; raise SystemExit(0 if "pi" in json.load(open(sys.argv[1])).get("hosts", {}) else 1)' "$hosts" 2>/dev/null; then
    ok "Pi host policy ready: $hosts"
  else
    warn "Pi has no host policy: a Pi lead's mutating tools are refused until $hosts names a pi host"
  fi
}

setup_pi() {
  local agent_dir="$PI_AGENT_DIR"
  local pi_bin="" version=""
  # Prerequisite: the Pi CLI. This installer never installs or updates it.
  if command -v pi >/dev/null 2>&1; then
    pi_bin="$(command -v pi)"
  elif [[ -x "$agent_dir/bin/pi" ]]; then
    pi_bin="$agent_dir/bin/pi"
  fi
  if [[ -n "$pi_bin" ]]; then
    version="$("$pi_bin" --version 2>/dev/null || true)"
    ok "Pi ${version:-installed} found at $pi_bin"
  else
    warn "Pi is not installed; install it with: curl -fsSL https://pi.dev/install.sh | sh"
  fi
  if [[ -e "$agent_dir" && ! -d "$agent_dir" ]]; then
    warn "$agent_dir exists and is not a directory; Pi setup skipped"
    return 0
  fi
  local parent
  parent="$(dirname "$agent_dir")"
  if [[ -e "$parent" && ! -d "$parent" ]]; then
    warn "$parent exists and is not a directory; Pi setup skipped"
    return 0
  fi
  mkdir -p "$agent_dir" || { warn "could not create $agent_dir; Pi setup skipped"; return 0; }
  setup_pi_settings "$agent_dir"
  setup_pi_instructions "$agent_dir"
  setup_pi_web_search "$agent_dir"
  setup_pi_starline "$agent_dir"
  setup_pi_local_extensions "$agent_dir"
  setup_pi_runtime_extension "$agent_dir"
  setup_pi_extension_json "$PI_RTK_CONFIG" "$agent_dir/extensions/pi-rtk-optimizer/config.json"
  setup_pi_extension_json "$PI_OLLAMA_CLOUD_CONFIG" "$agent_dir/ollama-cloud.json"
  setup_pi_extension_json "$PI_PERMISSION_CONFIG" "$agent_dir/extensions/pi-permission-system/config.json"
  # pi-lens (npm:pi-lens) is declared in the tracked base at user scope, so it loads in
  # every repo: Dart files use the Flutter SDK's language server from PATH, TypeScript
  # gets typescript-language-server (pi-lens installs it once Pi trusts the project).
  # The tracked base holds the read-only stance - no format/autofix writes, typos off -
  # merged under the user's global file; a repo's own .pi-lens.json still wins per field.
  setup_pi_extension_json "$PI_LENS_CONFIG" "$HOME/.pi-lens/config.json"
  report_pi_skills
  report_pi_rtk
  report_pi_web_search_key
  info "authorise a provider inside Pi with /login (or export its API key); this installer never writes credentials"
}

# --- zsh ------------------------------------------------------------------------
# .zshrc loads the powerlevel10k theme and two plugins from Oh My Zsh's custom dir.
# Oh My Zsh itself installs via its own script, so it is only reported when missing.
setup_zsh_plugins() {
  local custom="${ZSH_CUSTOM:-$HOME/.oh-my-zsh/custom}"
  if [[ ! -d "$HOME/.oh-my-zsh" ]]; then
    warn "Oh My Zsh not installed; .zshrc needs it: sh -c \"\$(curl -fsSL https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh)\" \"\" --unattended --keep-zshrc"
    return 0
  fi
  clone_if_missing "$custom/themes/powerlevel10k" https://github.com/romkatv/powerlevel10k.git
  clone_if_missing "$custom/plugins/zsh-autosuggestions" https://github.com/zsh-users/zsh-autosuggestions.git
  clone_if_missing "$custom/plugins/zsh-syntax-highlighting" https://github.com/zsh-users/zsh-syntax-highlighting.git
  ok "zsh theme and plugins present"
}

# --- stow -----------------------------------------------------------------------
MODULES=(git zsh nvim mise gh ghostty herdr fzf yazi slack agents bin)

stow_modules() {
  command -v stow >/dev/null 2>&1 || die "GNU Stow is not installed (brew install stow), or pass --no-stow"
  # Real folders for agent homes: stow links only the tracked entries inside them, so
  # sessions, credentials and history never land in this repo.
  mkdir -p "$HOME/.claude" "$HOME/.codex" "$HOME/.agents" "$HOME/.config/agent-runtime" "$HOME/.config/herdr"
  local module
  for module in "${MODULES[@]}"; do
    if [[ -d "$module" ]]; then
      info "stowing $module"
      stow "$module" || die "failed to stow $module"
    else
      warn "module $module not found, skipping"
    fi
  done
  ok "dotfiles stowed"
}

clone_if_missing "$AGENT_SKILLS_DIR" "$AGENT_SKILLS_REPO"
setup_skills
setup_pi
if [[ "$DO_PI_ONLY" -eq 1 ]]; then
  install_pi_mcp "$PI_AGENT_DIR"
  report_pi_host_policy
  ok "done (Pi only: skills linked and Pi set up; Claude Code and Codex were left alone)"
  exit 0
fi
setup_runtime
install_pi_mcp "$PI_AGENT_DIR"
report_pi_host_policy
setup_rastro
setup_config
setup_zsh_plugins
if [[ "$DO_STOW" -eq 1 ]]; then stow_modules; fi

ok "done"
if grep -q '"dotfiles"' "$HOME/.claude/plugins/known_marketplaces.json" 2>/dev/null; then
  warn "the old 'dotfiles' Claude marketplace is still registered; remove it once with: claude plugin marketplace remove dotfiles"
fi
cat <<'EOF'
Next steps:
  1. Restart your terminal, or: source ~/.zshrc
  2. Restart Claude Code and Codex so they pick up the generated config.
  3. Apps and CLI tools: brew bundle (reads ./Brewfile)
     Optional tools: mise, gh (gh auth login), Nerd Fonts, jq, ripgrep, fd, fzf, zoxide, yazi.
  4. Upstream skills: ./install.sh --upstream
  5. Pi: start it with 'pi', then /login to authorise a provider (the installer never writes credentials).
  6. Pi: 'pi mcp list' shows the agent-runtime server; a Pi lead needs the pi host in ~/.config/agent-runtime/hosts.json.
EOF

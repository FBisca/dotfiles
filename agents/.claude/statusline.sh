#!/bin/sh
# Claude Code status line: model, git branch, context bar, %, input tokens / auto-compact window, effort.
input=$(cat)
model=$(echo "$input" | jq -r '.model.display_name')
model_id=$(echo "$input" | jq -r '.model.id // "default"')
used=$(echo "$input" | jq -r '.context_window.used_percentage // empty')
tokens=$(echo "$input" | jq -r '.context_window.total_input_tokens // empty')
# .effort.level is absent when the model has no effort setting; it tracks /effort and --effort,
# not skill, subagent or ultrathink overrides.
effort=$(echo "$input" | jq -r '.effort.level // empty')

cwd=$(echo "$input" | jq -r '.workspace.current_dir // .cwd // empty')

bold=$(printf '\033[1m') dim=$(printf '\033[2m') reset=$(printf '\033[0m')
head="${bold}${model}${reset}"
if [ -n "$cwd" ]; then
  # A detached HEAD has no branch name; show its short sha instead.
  branch=$(git -C "$cwd" branch --show-current 2>/dev/null)
  [ -z "$branch" ] && branch=$(git -C "$cwd" rev-parse --short HEAD 2>/dev/null)
  [ -n "$branch" ] && head="${head}  $(printf '\033[35m')${branch}${reset}"
fi
tail=""
[ -n "$effort" ] && tail="  ${dim}${effort}${reset}"
[ -z "$used" ] && { printf '%s%s\n' "$head" "$tail"; exit 0; }

pct=$(printf '%.0f' "$used")
if [ "$pct" -ge 80 ]; then color=$(printf '\033[31m')
elif [ "$pct" -ge 50 ]; then color=$(printf '\033[33m')
else color=$(printf '\033[32m'); fi
fill=$((pct * 10 / 100))
bar=""
i=0
while [ "$i" -lt 10 ]; do # a loop, not tr: tr would split the multibyte glyphs in the C locale
  if [ "$i" -lt "$fill" ]; then bar="${bar}▰"; else bar="${bar}▱"; fi
  i=$((i + 1))
done

k() { awk -v n="$1" 'BEGIN { if (n >= 1000000) printf "%.1fM", n/1000000; else printf "%.0fk", n/1000 }'; }
# used_percentage is measured against the auto-compact window, which the input does not carry
# (context_window_size is the model's full window). Derive it from tokens / %, snapped to 50k;
# a whole % is too coarse below 5%, so reuse the last value seen for this model there.
cache="${TMPDIR:-/tmp}/claude-statusline-window-$(echo "$model_id" | tr -c 'A-Za-z0-9._-' _)"
window=""
if [ -n "$tokens" ] && [ "$pct" -ge 5 ]; then
  window=$(awk -v t="$tokens" -v p="$used" 'BEGIN { printf "%d", int(t * 100 / p / 50000 + 0.5) * 50000 }')
  echo "$window" >"$cache" 2>/dev/null
elif [ -r "$cache" ]; then
  window=$(cat "$cache")
fi
count=""
if [ -n "$tokens" ]; then
  count="  ${dim}$(k "$tokens")"
  [ -n "$window" ] && count="${count}/$(k "$window")"
  count="${count}${reset}"
fi

printf '%s  %s%s %d%%%s%s%s\n' "$head" "$color" "$bar" "$pct" "$reset" "$count" "$tail"

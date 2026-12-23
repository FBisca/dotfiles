# fzf key bindings and completion (Homebrew formula):
#   Ctrl+R history · Ctrl+T files · Ctrl+G cd into a directory · **<Tab> completion
(( $+commands[fzf] )) && source <(fzf --zsh)

# Hidden files included (dotfiles live there); fd still honours .gitignore
export FZF_DEFAULT_COMMAND="fd --type f --hidden --exclude .git"
export FZF_CTRL_T_COMMAND="$FZF_DEFAULT_COMMAND"
export FZF_ALT_C_COMMAND="fd --type d --hidden --exclude .git"  # used by fzf-cd-widget

export FZF_DEFAULT_OPTS="--height 40% --layout=reverse --preview '~/.config/fzf/preview.sh {}'"
export FZF_CTRL_R_OPTS="--no-preview"  # history lines are not files

# Rebind fzf-cd-widget to Ctrl+G
if (( $+widgets[fzf-cd-widget] )); then
  bindkey '^G' fzf-cd-widget
  bindkey -r '^[c'
fi

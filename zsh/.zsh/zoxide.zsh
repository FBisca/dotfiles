# zoxide: `z foo` jumps to the best-ranked directory matching foo, `zi foo` picks with fzf.
# Must load after compinit (Oh My Zsh runs it) for completions to work.
(( $+commands[zoxide] )) && eval "$(zoxide init zsh)"

# 🐚 Zsh Configuration

## What This Is

✅ **Safe to share**: no secrets, no tokens  
🧠 **Curated**: focused on ergonomics, clarity, and useful defaults  
🧩 **Modular**: structured to evolve cleanly with your dotfiles setup

## Included Features

- [Oh My Zsh](https://ohmyz.sh/) with `powerlevel10k` theme
- Plugins:
    - `zsh-autosuggestions`
    - `zsh-syntax-highlighting`
- Aliases for commonly used commands (`bat`, `ls`, etc.)
- FZF configuration and preview integration
- Clean support for future plugin splitting (optional)

### Navigation

| Key or command | Does |
|---|---|
| `Ctrl+R` | search history with fzf |
| `Ctrl+T` | insert file paths picked with fzf |
| `Ctrl+G` | cd into a directory below the current one |
| `z foo` / `zi foo` | jump to a visited directory (zoxide), best match or picked with fzf |
| `y` | open yazi; `q` leaves the shell in the directory you browsed to, `Q` does not |
| `z` / `Z` inside yazi | jump with fzf / zoxide |

## Status

Fully working, battle-tested shell setup. Minimal, but delightful.

---

🧩 Return to [dotfiles root](../README.md) for setup instructions and tool list.
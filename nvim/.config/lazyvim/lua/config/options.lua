-- Loaded before the plugins. LazyVim's own defaults: https://www.lazyvim.org/configuration/general

-- Match VS Code: plain line numbers, no animations.
vim.opt.relativenumber = false
vim.g.snacks_animate = false

-- Format on save is off, and autocmds.lua turns it on for Dart and for projects with Biome or Prettier.
vim.g.autoformat = false
vim.g.lazyvim_prettier_needs_config = true
vim.g.lazyvim_eslint_auto_format = false

vim.g.lazyvim_python_lsp = "basedpyright"

-- Explorer and searches cover the whole repository, like a VS Code workspace, not only the nearest package.
vim.g.root_spec = { { ".git" }, "cwd" }

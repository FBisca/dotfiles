-- Agent worktrees hold full copies of a repository, so keep them out of the searches.
local worktrees = { "**/.claude/worktrees", ".worktrees" }

return {
  {
    "folke/snacks.nvim",
    opts = {
      picker = {
        sources = {
          files = { hidden = true, exclude = worktrees },
          grep = { hidden = true, exclude = worktrees },
          explorer = { hidden = true, ignored = true }, -- like VS Code, which dims ignored files
        },
      },
    },
  },
  {
    "neovim/nvim-lspconfig",
    opts = {
      inlay_hints = { enabled = false }, -- `Space u h` shows them
      servers = {
        basedpyright = {
          settings = { basedpyright = { analysis = { typeCheckingMode = "standard" } } },
        },
      },
    },
  },
}

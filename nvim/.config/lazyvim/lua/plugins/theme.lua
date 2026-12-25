return {
  { "Mofiqul/vscode.nvim", lazy = true },
  { "navarasu/onedark.nvim", lazy = true },
  {
    "LazyVim/LazyVim",
    opts = {
      colorscheme = function()
        require("config.theme").apply()
      end,
    },
  },
  {
    "nvim-lualine/lualine.nvim",
    opts = function(_, opts)
      opts.options.theme = function()
        return require("config.theme").lualine()
      end
      opts.options.section_separators = ""
      opts.options.component_separators = ""
    end,
  },
  {
    "akinsho/bufferline.nvim",
    opts = function(_, opts)
      opts.options.always_show_bufferline = true
      opts.highlights = function()
        return require("config.theme").bufferline()
      end
    end,
  },
}

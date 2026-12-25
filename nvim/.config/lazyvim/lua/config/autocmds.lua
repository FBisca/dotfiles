-- Loaded after the plugins.
local group = vim.api.nvim_create_augroup("user_config", { clear = true })

-- Format on save only where the project has chosen a formatter, so other files never get surprise diffs.
-- `Space c f` still formats any file by hand.
local formatter_files = {
  "biome.json",
  "biome.jsonc",
  ".prettierrc",
  ".prettierrc.json",
  ".prettierrc.js",
  ".prettierrc.cjs",
  ".prettierrc.mjs",
  ".prettierrc.yaml",
  ".prettierrc.yml",
  "prettier.config.js",
  "prettier.config.cjs",
  "prettier.config.mjs",
}

vim.api.nvim_create_autocmd("FileType", {
  group = group,
  pattern = { "dart", "javascript", "javascriptreact", "typescript", "typescriptreact", "json", "jsonc", "css", "scss" },
  callback = function(event)
    vim.b[event.buf].autoformat = event.match == "dart" or vim.fs.root(event.buf, formatter_files) ~= nil
  end,
})

-- The theme belongs to the project, so check it again when the folder changes.
vim.api.nvim_create_autocmd("DirChanged", {
  group = group,
  callback = function()
    require("config.theme").apply()
  end,
})

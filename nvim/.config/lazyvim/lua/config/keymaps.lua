-- The VS Code keys that a terminal can receive and that do not replace a useful Vim key.
-- LazyVim already has Ctrl+S to save and Ctrl+/ for the terminal.
local map = vim.keymap.set

map("n", "<C-p>", function() Snacks.picker.files() end, { desc = "Quick Open" })
map("n", "<F2>", vim.lsp.buf.rename, { desc = "Rename Symbol" })
map("n", "<F12>", function() Snacks.picker.lsp_definitions() end, { desc = "Go to Definition" })
map("n", "<S-F12>", function() Snacks.picker.lsp_references() end, { desc = "Find References" })

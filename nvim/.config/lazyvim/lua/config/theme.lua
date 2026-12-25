-- One theme per project, like VS Code's workspace settings.
--   app-flutter, with all its worktrees: "Atom Background Modified"
--   everything else:                     "Dark Modern"
-- The interface colours come from the two VS Code theme files.
local M = {}

local ui = {
  atom = {
    editor = "#1E1E1E",
    fg = "#ABB2BF",
    bright = "#D7DAE0",
    muted = "#9DA5B4",
    side = "#252526",
    tab = "#2D2D2D",
    border = "#181A1F",
    line = "#222222",
    line_nr = "#636D83",
    selected = "#37373D",
    menu_selected = "#092941",
    match = "#18A3FF",
    accent = "#528BFF",
    visual = "#264F78",
    guide = "#333539",
    guide_active = "#626772",
  },
  modern = {
    editor = "#1F1F1F",
    fg = "#CCCCCC",
    bright = "#FFFFFF",
    muted = "#9D9D9D",
    side = "#181818",
    tab = "#181818",
    border = "#2B2B2B",
    line = "#282828",
    line_nr = "#6E7681",
    selected = "#37373D",
    menu_selected = "#04395E",
    match = "#2AAAFF",
    accent = "#0078D4",
    visual = "#264F78",
    guide = "#404040",
    guide_active = "#707070",
  },
}

---The folder Neovim was asked to open, or the current one.
local function project_dir()
  local arg = vim.fn.argc() > 0 and vim.v.vim_did_enter == 0 and vim.fn.fnamemodify(vim.fn.argv(0), ":p")
  if not arg then
    return vim.fn.getcwd()
  end
  return vim.fn.isdirectory(arg) == 1 and arg or vim.fs.dirname(arg)
end

---A worktree can live anywhere, but its shared git folder is always the main checkout's.
function M.name()
  local result = vim
    .system({ "git", "-C", project_dir(), "rev-parse", "--path-format=absolute", "--git-common-dir" }, { text = true })
    :wait()
  local is_flutter = result.code == 0 and vim.trim(result.stdout):match("/app%-flutter/%.git$")
  return is_flutter and "atom" or "modern"
end

local function interface(c)
  local groups = {
    Normal = { fg = c.fg, bg = c.editor },
    NormalNC = { fg = c.fg, bg = c.editor },
    SignColumn = { bg = c.editor },
    EndOfBuffer = { fg = c.editor, bg = c.editor },
    CursorLine = { bg = c.line },
    LineNr = { fg = c.line_nr, bg = c.editor },
    CursorLineNr = { fg = c.fg, bg = c.editor },
    Visual = { bg = c.visual },
    WinSeparator = { fg = c.border, bg = c.editor },
    NormalFloat = { fg = c.fg, bg = c.side },
    FloatBorder = { fg = c.guide_active, bg = c.side },
    FloatTitle = { fg = c.bright, bg = c.side },
    Pmenu = { fg = c.fg, bg = c.side },
    PmenuSel = { bg = c.menu_selected },
    BlinkCmpLabelMatch = { fg = c.match },
    TreesitterContext = { bg = c.editor },
    TreesitterContextBottom = { underline = true, sp = c.border },
    Directory = { fg = c.fg },
    SnacksPickerDir = { fg = c.muted },
    SnacksPickerDirectory = { fg = c.fg },
    SnacksPickerPathHidden = { fg = c.fg },
    SnacksPickerPathIgnored = { fg = "#8C8C8C" },
    SnacksPickerGitStatusIgnored = { fg = "#8C8C8C" },
    SnacksPickerGitStatusModified = { fg = "#E2C08D" },
    SnacksPickerGitStatusUntracked = { fg = "#73C991" },
    SnacksPickerInputBorder = { fg = c.guide_active, bg = c.side },
    SnacksPickerInputTitle = { fg = c.bright, bg = c.side },
    SnacksPickerMatch = { fg = c.match },
    SnacksPickerListCursorLine = { bg = c.selected },
    SnacksIndent = { fg = c.guide },
    SnacksIndentScope = { fg = c.guide_active },
    TabLineFill = { bg = c.side },
  }
  for group, value in pairs(groups) do
    vim.api.nvim_set_hl(0, group, value)
  end
end

---Syntax groups where the Neovim scheme and the VS Code theme disagree. A string is a colour.
local syntax = {
  atom = {
    ["@attribute"] = "#C678DD",
    ["@constructor"] = "#E5C07B",
    ["@operator"] = "#C678DD",
    ["@property"] = "#ABB2BF",
    ["@property.json"] = "#E06C75",
    ["@property.yaml"] = "#E06C75",
    ["@punctuation.bracket"] = "#ABB2BF",
    ["@punctuation.delimiter"] = "#ABB2BF",
    ["@punctuation.special"] = "#98C379",
    ["@variable"] = "#ABB2BF",
    ["@variable.member"] = "#ABB2BF",
    ["@variable.parameter"] = "#ABB2BF",
  },
  modern = {
    ["@constructor.tsx"] = "#4EC9B0",
    ["@constructor.typescript"] = "#4EC9B0",
    ["@keyword.conditional.ternary"] = "#D4D4D4",
    ["@keyword.coroutine"] = "#C586C0",
    ["@operator"] = "#D4D4D4",
    ["@punctuation.special"] = "#569CD6",
    ["@type.builtin.python"] = "#4EC9B0",
    ["@variable"] = "#9CDCFE",
  },
}

local function atom()
  require("onedark").setup({
    style = "dark",
    code_style = { comments = "none" },
    colors = {
      bg0 = ui.atom.editor,
      bg1 = ui.atom.side,
      bg2 = ui.atom.tab,
      bg3 = ui.atom.selected,
      bg_d = ui.atom.side,
      red = "#E06C75",
    },
  })
  require("onedark").load()
end

local function modern()
  require("vscode").setup({ color_overrides = { d_gray_170 = ui.modern.fg, d_black_40 = ui.modern.side } })
  require("vscode").load("dark")
end

function M.apply()
  local name = M.name()
  if name == M.current then
    return
  end
  M.current = name
  if name == "atom" then
    atom()
  else
    modern()
  end
  interface(ui[name])
  for group, colour in pairs(syntax[name]) do
    vim.api.nvim_set_hl(0, group, { fg = colour })
  end
  if name == "atom" then
    -- This VS Code theme ignores the colours that a language server sends, so drop them here too.
    for _, group in ipairs(vim.fn.getcompletion("@lsp", "highlight")) do
      vim.api.nvim_set_hl(0, group, {})
    end
  end
  vim.api.nvim_exec_autocmds("ColorScheme", { pattern = vim.g.colors_name })
end

---Tabs like VS Code's: the active one takes the editor's background.
function M.bufferline()
  local c = ui[M.current or "modern"]
  local groups = {
    fill = { bg = c.side },
    background = { fg = c.muted, bg = c.tab },
    buffer_visible = { fg = c.muted, bg = c.tab },
    buffer_selected = { fg = c.bright, bg = c.editor, bold = false, italic = false },
    indicator_selected = { fg = c.accent, bg = c.editor },
    offset_separator = { fg = c.border, bg = c.side },
  }
  for _, part in ipairs({ "close_button", "modified", "duplicate", "separator", "diagnostic", "numbers" }) do
    groups[part] = { bg = c.tab }
    groups[part .. "_visible"] = { bg = c.tab }
    groups[part .. "_selected"] = { bg = c.editor }
  end
  for _, part in ipairs({ "error", "warning", "info", "hint" }) do
    for _, name in ipairs({ part, part .. "_diagnostic" }) do
      groups[name] = { bg = c.tab }
      groups[name .. "_visible"] = { bg = c.tab }
      groups[name .. "_selected"] = { bg = c.editor, bold = false, italic = false }
    end
  end
  for _, name in ipairs({ "separator", "separator_visible", "separator_selected" }) do
    groups[name].fg = c.border
  end
  return groups
end

---A flat status bar, with the mode in the accent colour.
function M.lualine()
  local c = ui[M.current or "modern"]
  local bar = { fg = c.muted, bg = c.side }
  local theme = { normal = { a = { fg = "#FFFFFF", bg = c.accent, gui = "bold" }, b = bar, c = bar } }
  for mode, colour in pairs({ insert = "#2EA043", visual = "#9966CC", replace = "#C74E39", command = "#9E6A03" }) do
    theme[mode] = { a = { fg = "#FFFFFF", bg = colour, gui = "bold" }, b = bar, c = bar }
  end
  theme.inactive = { a = bar, b = bar, c = bar }
  return theme
end

return M

# yazi file manager. `y` opens it and, on `q`, leaves the shell in the directory you
# were browsing (`Q` quits without moving). From https://yazi-rs.github.io/docs/quick-start
y() {
  local tmp cwd
  tmp="$(mktemp -t "yazi-cwd.XXXXXX")" || return
  command yazi "$@" --cwd-file="$tmp"
  IFS= read -r -d '' cwd < "$tmp"
  [[ "$cwd" != "$PWD" && -d "$cwd" ]] && builtin cd -- "$cwd"
  command rm -f -- "$tmp"
}

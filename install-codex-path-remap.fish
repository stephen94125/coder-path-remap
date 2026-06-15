#!/usr/bin/env fish

# Install the codex-path-remap fish function.
# This script writes:
#   ~/.config/fish/functions/codex-path-remap.fish
# The function delegates to the absolute path of ./codex-path-remap.sh
# next to this installer.

set -l function_name codex-path-remap
set -l installer_file (status --current-filename)
set -l installer_dir (cd (dirname "$installer_file"); and pwd)
set -l remap_script "$installer_dir/codex-path-remap.sh"
set -l functions_dir "$HOME/.config/fish/functions"
set -l target "$functions_dir/$function_name.fish"
set -l ts (date +%Y%m%d-%H%M%S)

if not test -f "$remap_script"
    echo "install-codex-path-remap: missing script: $remap_script" >&2
    echo "Put install-codex-path-remap-sh.fish next to codex-path-remap.sh, then rerun." >&2
    exit 1
end

chmod +x "$remap_script"
mkdir -p "$functions_dir"

set -l escaped_script (string escape -- "$remap_script")
set -l tmp "$target.tmp.$ts"

begin
    printf '%s\n' 'function codex-path-remap --description "Remap Codex workspace path metadata"'
    printf '%s\n' "    set -l script $escaped_script"
    printf '%s\n' ''
    printf '%s\n' '    if not test -x "$script"'
    printf '%s\n' '        echo "codex-path-remap: script not found or not executable: $script" >&2'
    printf '%s\n' '        return 1'
    printf '%s\n' '    end'
    printf '%s\n' ''
    printf '%s\n' '    "$script" $argv'
    printf '%s\n' 'end'
end > "$tmp"

if test -f "$target"
    if command -q cmp; and cmp -s "$tmp" "$target"
        rm -f "$tmp"
        echo "codex-path-remap function already up to date: $target"
        exit 0
    end

    cp -p "$target" "$target.bak.$ts"
    echo "backup created: $target.bak.$ts"
end

mv "$tmp" "$target"

echo "installed fish function: $target"
echo "delegates to script    : $remap_script"
echo "try: codex-path-remap --help"

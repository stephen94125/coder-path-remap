#!/usr/bin/env bash
set -euo pipefail

# ==========================================
# CODEX PATH REMAPPER
# Fix Codex workspace path metadata
# ==========================================

# === Cyber neon colors ===
CYAN='\033[0;36m'
PINK='\033[0;35m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
PURPLE='\033[0;35m'
WHITE='\033[1;37m'
GRAY='\033[0;90m'
NC='\033[0m'

# === Status badges ===
INFO="[${CYAN} i ${NC}]"
SUCCESS="[${GREEN} OK ${NC}]"
CLEAN="[${PINK} FIX ${NC}]"
SCAN="[${PURPLE} SCN ${NC}]"
SKIP="[${PINK} SKP ${NC}]"
WARN="[${YELLOW} WRN ${NC}]"
FAIL="[${RED} ERR ${NC}]"

CODEX_DIR="${CODEX_DIR:-$HOME/.codex}"
DRY_RUN=false
FORCE=false
OLD_PATH=""
NEW_PATH=""
TS="$(date +%Y%m%d-%H%M%S)"

SCRIPT_FILE="${BASH_SOURCE[0]}"
SCRIPT_DIR="$(cd "$(dirname "$SCRIPT_FILE")" && pwd)"
PY_DIR="$SCRIPT_DIR/python"

usage() {
    cat <<EOF
codex-path-remap — Remap Codex workspace path metadata

Usage:
  codex-path-remap [--dry-run] [--force] <old-path> <new-path>

Flags:
  --dry-run        Preview changes without writing
  --force          Bypass folder existence guard rails only

Workspace folder behavior:
  - If <old-path> exists and <new-path> does not exist:
      move <old-path> → <new-path> before patching metadata.
  - If <old-path> does not exist and <new-path> exists:
      assume the folder was already moved.
  - Before any folder move or metadata patch:
      require <old-path> to exist in functional Codex metadata targets.
  - If both exist, abort.
  - If neither exists, abort unless --force is used.

Expected helper scripts:
  python/codex-paths.py
  python/codex-sqlite-patch.py
  python/codex-jsonl-patch.py
  python/codex-text-patch.py
  python/codex-global-state-patch.py
  python/codex-target-counts.py
  python/codex-verify.py

What it patches:
  - any SQLite DB under ~/.codex with a threads table and matching OLD path
      - examples:
        - ~/.codex/state_5.sqlite
        - ~/.codex/sqlite/state_5.sqlite
      - threads.cwd
      - threads.sandbox_policy

  - ~/.codex/sessions/**/*.jsonl
      - session_meta.payload.cwd
      - turn_context.payload.cwd
      - path strings inside those metadata records

  - ~/.codex/archived_sessions/**/*.jsonl
      - same as above

  - ~/.codex/config.toml

  - ~/.codex/.codex-global-state.json
      - electron-saved-workspace-roots
      - project-order
      - active-workspace-roots

What it does NOT patch:
  - ~/.codex/session_index.jsonl
  - .codex-global-state.json prompt-history
  - projectless sessions unless you explicitly pass their path
  - actual project directory on disk

EOF
}

expand_path() {
    python3 "$PY_DIR/codex-paths.py" "$1"
}

dry_run_arg() {
    if [[ "$DRY_RUN" == "true" ]]; then
        printf '%s\n' "--dry-run"
    fi
}

banner() {
    echo -e "${PURPLE}========================================"
    echo -e "   🛰️  CODEX PATH REMAPPER"
    echo -e "========================================${NC}\n"

    echo -e "$INFO Codex dir : ${CYAN}$CODEX_DIR${NC}"
    echo -e "$INFO Python dir: ${CYAN}$PY_DIR${NC}"
    echo -e "$INFO Old path  : ${RED}$OLD_PATH${NC}"
    echo -e "$INFO New path  : ${GREEN}$NEW_PATH${NC}"

    if [[ "$DRY_RUN" == "true" ]]; then
        echo -e "$WARN Mode      : ${YELLOW}DRY RUN${NC}"
    else
        echo -e "$INFO Mode      : ${GREEN}WRITE${NC}"
    fi

    echo -e "$INFO Global    : ${GREEN}patch saved roots/order/active roots${NC}"
    echo -e "$SKIP Prompt    : ${PINK}skip prompt-history${NC}"

    echo ""
}

require_tools() {
    local missing=0

    for cmd in python3 grep cp pgrep osascript mkdir mv find awk sed; do
        if ! command -v "$cmd" >/dev/null 2>&1; then
            echo -e "$FAIL Missing command: $cmd"
            missing=1
        fi
    done

    local required_scripts=(
        "$PY_DIR/codex-paths.py"
        "$PY_DIR/codex-sqlite-patch.py"
        "$PY_DIR/codex-jsonl-patch.py"
        "$PY_DIR/codex-text-patch.py"
        "$PY_DIR/codex-global-state-patch.py"
        "$PY_DIR/codex-target-counts.py"
        "$PY_DIR/codex-verify.py"
    )

    for script in "${required_scripts[@]}"; do
        if [[ ! -f "$script" ]]; then
            echo -e "$FAIL Missing helper script: $script"
            missing=1
        fi
    done

    if [[ "$missing" -ne 0 ]]; then
        exit 1
    fi
}

codex_processes() {
    pgrep -fl 'Codex\.app|openai-codex-electron|@openai/codex|node_modules/.bin/codex|(^|[ /])codex($|[[:space:]])' 2>/dev/null \
        | grep -Ev 'codex\.system|file_Users_stephen_codex|chrome-devtools-mcp|antigravity|Antigravity|grep|awk|codex-path-remap' \
        || true
}

ensure_codex_closed() {
    echo -e "$SCAN Closing/checking Codex Desktop/CLI processes..."

    osascript -e 'tell application "Codex" to quit' 2>/dev/null || true
    sleep 2

    local matches
    matches="$(codex_processes)"

    if [[ -n "$matches" ]]; then
        echo -e "$FAIL Codex Desktop/CLI is still running:"
        echo "$matches"
        echo -e "$INFO Close Codex GUI and all Codex CLI sessions, then rerun."
        exit 1
    fi

    echo -e "  $SUCCESS Codex Desktop/CLI looks closed."
    echo ""
}


run_patch_py() {
    local script="$1"
    shift

    if [[ "$DRY_RUN" == "true" ]]; then
        python3 "$script" --dry-run "$@"
    else
        python3 "$script" "$@"
    fi
}

metadata_old_path_exists() {
    if [[ -f "$CODEX_DIR/state_5.sqlite" ]] &&
       LC_ALL=C grep -aqF "$OLD_PATH" "$CODEX_DIR/state_5.sqlite"; then
        return 0
    fi

    local file
    for file in \
        "$CODEX_DIR/config.toml" \
        "$CODEX_DIR/.codex-global-state.json" \
        "$CODEX_DIR/session_index.jsonl"
    do
        if [[ -f "$file" ]] && grep -qF "$OLD_PATH" "$file"; then
            return 0
        fi
    done

    local dir
    for dir in "$CODEX_DIR/sessions" "$CODEX_DIR/archived_sessions"; do
        if [[ -d "$dir" ]] &&
           find "$dir" -type f -name '*.jsonl' -exec grep -qF "$OLD_PATH" {} + 2>/dev/null; then
            return 0
        fi
    done

    return 1
}

target_counts() {
    python3 "$PY_DIR/codex-target-counts.py" "$CODEX_DIR" "$OLD_PATH"
}

target_total() {
    target_counts | awk -F= '$1 == "total" { print $2 }'
}

print_target_counts() {
    target_counts | sed 's/^/    /'
}

prepare_workspace_folder() {
    echo -e "$SCAN Workspace folder checks..."

    if [[ -d "$OLD_PATH" && ! -e "$NEW_PATH" ]]; then
        if [[ "$DRY_RUN" == "true" ]]; then
            echo -e "  $SKIP would mkdir: $(dirname "$NEW_PATH")"
            echo -e "  $SKIP would move : $OLD_PATH → $NEW_PATH"
        else
            mkdir -p "$(dirname "$NEW_PATH")"
            mv "$OLD_PATH" "$NEW_PATH"
            echo -e "  $SUCCESS moved: $OLD_PATH → $NEW_PATH"
        fi
        echo ""
        return 0
    fi

    if [[ -d "$OLD_PATH" && -e "$NEW_PATH" ]]; then
        echo -e "  $FAIL Both old and new paths exist."
        echo -e "       OLD: $OLD_PATH"
        echo -e "       NEW: $NEW_PATH"
        echo -e "  $INFO Refusing to guess which folder is real. Human chaos containment engaged."
        exit 1
    fi

    if [[ ! -d "$OLD_PATH" && -d "$NEW_PATH" ]]; then
        echo -e "  $SUCCESS Old folder is gone and new folder exists."
        echo -e "  $INFO Assuming workspace folder was already moved."

        echo ""
        return 0
    fi

    if [[ ! -d "$OLD_PATH" && ! -e "$NEW_PATH" ]]; then
        if [[ "$FORCE" == "true" ]]; then
            echo -e "  $WARN Neither old nor new folder exists, but --force is set."
            echo ""
            return 0
        fi

        echo -e "  $FAIL Neither old nor new folder exists."
        echo -e "       OLD: $OLD_PATH"
        echo -e "       NEW: $NEW_PATH"
        echo -e "  $INFO Use --force only if you are intentionally doing metadata-only repair."
        exit 1
    fi
}

preflight_sanity() {
    echo -e "$SCAN Preflight sanity checks..."

    if [[ "$OLD_PATH" == "$NEW_PATH" ]]; then
        echo -e "  $FAIL Old path and new path are identical."
        exit 1
    fi

    local total
    total="$(target_total)"

    echo -e "  $INFO Functional target counts:"
    print_target_counts

    if [[ -z "$total" || "$total" == "0" ]]; then
        echo -e "  $FAIL No functional Codex metadata targets reference old path:"
        echo -e "       $OLD_PATH"
        echo -e "  $INFO Raw transcript / prompt-history hits do not count."
        echo -e "  $INFO This usually means the remap already ran, or you passed the wrong old path."
        exit 1
    fi

    echo -e "  $SUCCESS Preflight passed."
    echo ""
}


backup_file() {
    local file="$1"

    if [[ ! -f "$file" ]]; then
        return 0
    fi

    local backup="${file}.bak.${TS}"

    if [[ "$DRY_RUN" == "true" ]]; then
        echo -e "  $SKIP would backup: $file → $backup"
        return 0
    fi

    cp -p "$file" "$backup"
    echo -e "  $SUCCESS backup: $backup"
}

patch_sqlite_dbs() {
    echo -e "$SCAN SQLite state DBs with threads table"

    local found=0

    while IFS=$'\t' read -r count db; do
        [[ -z "${count:-}" || -z "${db:-}" ]] && continue

        found=1

        echo -e "  $INFO DB: ${CYAN}$db${NC}"
        echo -e "  $INFO functional old-path rows: $count"

        if [[ ! -f "$db" ]]; then
            echo -e "  $SKIP Missing: $db"
            echo ""
            continue
        fi

        backup_file "$db"

        run_patch_py "$PY_DIR/codex-sqlite-patch.py" \
            "$db" \
            "$OLD_PATH" \
            "$NEW_PATH"

        echo ""
    done < <(python3 "$PY_DIR/codex-target-counts.py" --sqlite-dbs-with-old "$CODEX_DIR" "$OLD_PATH")

    if [[ "$found" -eq 0 ]]; then
        echo -e "  $SKIP No SQLite state DB has functional old-path rows."
        echo ""
    fi
}

patch_jsonl_tree() {
    local root="$1"
    local label="$2"

    echo -e "$SCAN JSONL: $label"

    if [[ ! -d "$root" ]]; then
        echo -e "  $SKIP Missing: $root"
        echo ""
        return 0
    fi

    if [[ "$DRY_RUN" == "true" ]]; then
        python3 "$PY_DIR/codex-jsonl-patch.py" \
            --dry-run \
            --backup-suffix ".bak.$TS" \
            "$root" \
            "$OLD_PATH" \
            "$NEW_PATH"
    else
        python3 "$PY_DIR/codex-jsonl-patch.py" \
            --backup-suffix ".bak.$TS" \
            "$root" \
            "$OLD_PATH" \
            "$NEW_PATH"
    fi

    echo ""
}

patch_text_file_exact() {
    local file="$1"
    local label="$2"

    echo -e "$SCAN Text: $label"

    if [[ ! -f "$file" ]]; then
        echo -e "  $SKIP Missing: $file"
        echo ""
        return 0
    fi

    if ! grep -qF "$OLD_PATH" "$file"; then
        echo -e "  $SKIP No old path found."
        echo ""
        return 0
    fi

    if [[ "$DRY_RUN" == "true" ]]; then
        python3 "$PY_DIR/codex-text-patch.py" \
            --dry-run \
            --backup-suffix ".bak.$TS" \
            "$file" \
            "$OLD_PATH" \
            "$NEW_PATH"
    else
        python3 "$PY_DIR/codex-text-patch.py" \
            --backup-suffix ".bak.$TS" \
            "$file" \
            "$OLD_PATH" \
            "$NEW_PATH"
    fi

    echo ""
}

patch_global_state() {
    local file="$CODEX_DIR/.codex-global-state.json"

    echo -e "$SCAN Global state: .codex-global-state.json"

    if [[ ! -f "$file" ]]; then
        echo -e "  $SKIP Missing: $file"
        echo ""
        return 0
    fi

    if ! grep -qF "$OLD_PATH" "$file"; then
        echo -e "  $SKIP No old path found."
        echo ""
        return 0
    fi

    if [[ "$DRY_RUN" == "true" ]]; then
        python3 "$PY_DIR/codex-global-state-patch.py" \
            --dry-run \
            --backup-suffix ".bak.$TS" \
            "$file" \
            "$OLD_PATH" \
            "$NEW_PATH"
    else
        python3 "$PY_DIR/codex-global-state-patch.py" \
            --backup-suffix ".bak.$TS" \
            "$file" \
            "$OLD_PATH" \
            "$NEW_PATH"
    fi

    echo ""
}

verify_leftovers() {
    echo -e "$SCAN Verification: remaining old path references"

    python3 "$PY_DIR/codex-verify.py" \
        "$CODEX_DIR" \
        "$OLD_PATH"

    echo ""
}

main() {
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --dry-run)
                DRY_RUN=true
                shift
                ;;
            --force)
                FORCE=true
                shift
                ;;
            -h|--help)
                usage
                exit 0
                ;;
            *)
                break
                ;;
        esac
    done

    if [[ $# -ne 2 ]]; then
        usage
        exit 1
    fi

    require_tools

    OLD_PATH="$(expand_path "$1")"
    NEW_PATH="$(expand_path "$2")"

    if [[ ! -d "$CODEX_DIR" ]]; then
        echo -e "$FAIL Codex dir not found: $CODEX_DIR"
        exit 1
    fi

    banner
    ensure_codex_closed
    preflight_sanity
    prepare_workspace_folder

    echo -e "${WHITE}🚧 Patch order${NC}"
    echo -e "  1. SQLite state DBs: threads.cwd + threads.sandbox_policy"
    echo -e "  2. Active session JSONL metadata"
    echo -e "  3. Archived session JSONL metadata"
    echo -e "  4. config.toml"
    echo -e "  5. .codex-global-state.json saved roots/order/active roots"
    echo ""

    patch_sqlite_dbs
    patch_jsonl_tree "$CODEX_DIR/sessions" "sessions"
    patch_jsonl_tree "$CODEX_DIR/archived_sessions" "archived_sessions"
    patch_text_file_exact "$CODEX_DIR/config.toml" "config.toml"
    patch_global_state
    verify_leftovers

    if [[ "$DRY_RUN" == "true" ]]; then
        echo -e "$WARN DRY RUN complete. No files were changed."
    else
        echo -e "$SUCCESS Remap complete."
        echo -e "$GRAY Backup files created with suffix: .bak.$TS$NC"
    fi

    echo -e "\n${PURPLE}========================================"
    echo -e "   ✨ CODEX METADATA REALITY PATCHED"
    echo -e "========================================${NC}"
}

main "$@"

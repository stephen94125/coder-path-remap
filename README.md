# codex-path-remap

A local metadata repair tool for moving or renaming Codex workspaces without losing the existing Codex chat/thread history.

Repository:

```text
https://github.com/stephen94125/coder-path-remap.git
```

## Status

* [o] Codex
* [ ] Claude Code
* [ ] anti

`[o]` means the target has been tested in a real local migration. The unchecked items are placeholders for future adapters. Because apparently one AI tool storing local project state in a surprising place was not enough entertainment.

## What problem does this solve?

Codex stores workspace paths in local metadata. If you rename or move a project directory, Codex Desktop may still point existing threads at the old path.

Typical symptoms:

* The project appears in the Codex sidebar, but its chat list is empty.
* Existing chats show a missing-directory warning.
* Search can still find old threads, but the project view cannot list them correctly.
* The actual files moved fine, but Codex metadata did not follow.

`coder-path-remap` updates the relevant local Codex metadata from an old workspace path to a new workspace path.

## Safety model

Before modifying metadata, the tool creates timestamped backups for files it writes.

Examples:

```text
~/.codex/sqlite/state_5.sqlite.bak.<timestamp>
~/.codex/state_5.sqlite.bak.<timestamp>
~/.codex/config.toml.bak.<timestamp>
~/.codex/.codex-global-state.json.bak.<timestamp>
```

The tool also supports `--dry-run`, which previews what would be changed without writing anything.

If you want an extra full backup before doing anything, back up the entire Codex directory first.

Fish:

```fish
set TS (date +%Y%m%d-%H%M%S)
set CODEX_BACKUP ~/.codex.backup.$TS

cp -a ~/.codex $CODEX_BACKUP

echo "backup created:"
echo $CODEX_BACKUP
du -sh $CODEX_BACKUP
```

Bash / zsh:

```bash
TS="$(date +%Y%m%d-%H%M%S)"
CODEX_BACKUP="$HOME/.codex.backup.$TS"

cp -a "$HOME/.codex" "$CODEX_BACKUP"

echo "backup created:"
echo "$CODEX_BACKUP"
du -sh "$CODEX_BACKUP"
```

## Installation

Clone the repository:

```bash
git clone https://github.com/stephen94125/coder-path-remap.git
cd coder-path-remap
```

Make the main script executable:

```bash
chmod +x ./codex-path-remap.sh
```

### Optional: install the fish function

If you use fish, install the autoloaded fish function:

```fish
chmod +x ./install-codex-path-remap.fish
./install-codex-path-remap.fish
```

This writes:

```text
~/.config/fish/functions/codex-path-remap.fish
```

The generated function delegates to the absolute path of the adjacent `codex-path-remap.sh` script.

After installation:

```fish
codex-path-remap --help
```

## Usage

Always run a dry run first:

```bash
./codex-path-remap.sh --dry-run <old-workspace-path> <new-workspace-path>
```

If the output looks correct, run the actual remap:

```bash
./codex-path-remap.sh <old-workspace-path> <new-workspace-path>
```

With the fish function installed:

```fish
codex-path-remap --dry-run <old-workspace-path> <new-workspace-path>
codex-path-remap <old-workspace-path> <new-workspace-path>
```

## Example

The example below is redacted. Replace the placeholder paths with your real paths.

```bash
./codex-path-remap.sh \
  <OLD_WORKSPACE_PATH> \
  <NEW_WORKSPACE_PATH>
```

Example output:

```text
========================================
   🛰  CODEX PATH REMAPPER
========================================

[ i ] Codex dir : <CODEX_DIR>
[ i ] Python dir: <REPO_DIR>/python
[ i ] Old path  : <OLD_WORKSPACE_PATH>
[ i ] New path  : <NEW_WORKSPACE_PATH>
[ i ] Mode      : WRITE
[ i ] Global    : patch saved roots/order/active roots
[ SKP ] Prompt    : skip prompt-history

[ SCN ] Closing/checking Codex Desktop/CLI processes...
  [ OK ] Codex Desktop/CLI looks closed.

[ SCN ] Preflight sanity checks...
  [ i ] Functional target counts:
    sqlite=12
    sessions=144
    archived_sessions=25
    config=1
    global_state=3
    sqlite_db:<CODEX_DIR>/sqlite/state_5.sqlite=7
    sqlite_db:<CODEX_DIR>/state_5.sqlite=5
    total=185
  [ OK ] Preflight passed.

[ SCN ] Workspace folder checks...
  [ OK ] moved: <OLD_WORKSPACE_PATH> → <NEW_WORKSPACE_PATH>

🚧 Patch order
  1. SQLite state DBs: threads.cwd + threads.sandbox_policy
  2. Active session JSONL metadata
  3. Archived session JSONL metadata
  4. config.toml
  5. .codex-global-state.json saved roots/order/active roots

[ SCN ] SQLite state DBs with threads table
  [ i ] DB: <CODEX_DIR>/sqlite/state_5.sqlite
  [ i ] functional old-path rows: 7
  [ OK ] backup: <CODEX_DIR>/sqlite/state_5.sqlite.bak.<TIMESTAMP>
  threads matched       : 7
  cwd updates           : 7
  sandbox_policy updates: 6
  thread rows updated   : 7

  [ i ] DB: <CODEX_DIR>/state_5.sqlite
  [ i ] functional old-path rows: 5
  [ OK ] backup: <CODEX_DIR>/state_5.sqlite.bak.<TIMESTAMP>
  threads matched       : 5
  cwd updates           : 5
  sandbox_policy updates: 4
  thread rows updated   : 5

[ SCN ] JSONL: sessions
  files scanned   : 62
  files changed   : 6
  records changed : 144

[ SCN ] JSONL: archived_sessions
  files scanned   : 3
  files changed   : 1
  records changed : 25

[ SCN ] Text: config.toml
  replacements: 1

[ SCN ] Global state: .codex-global-state.json
  raw old path hits       : 3
  functional replacements : 3
  active-workspace-roots         : 1
  electron-saved-workspace-roots : 1
  project-order                  : 1

[ SCN ] Verification: remaining old path references
  SQLite DB functional old path rows:
    <CODEX_DIR>/sqlite/state_5.sqlite: 0
    <CODEX_DIR>/state_5.sqlite: 0
  sessions jsonl files with old path         : 1 files / 80 hits
  archived jsonl files with old path         : 0 files / 0 hits
  config.toml old path hits                  : 0
  global-state functional old path hits      : 0
  global-state raw old path hits             : 0
  session_index old path hits                : 0

[ OK ] Remap complete.
 Backup files created with suffix: .bak.<TIMESTAMP>

========================================
   ✨ CODEX METADATA REALITY PATCHED
========================================
```

## Workspace folder behavior

The script also handles the project directory move itself, with guard rails:

* If `<old-path>` exists and `<new-path>` does not exist, it moves `<old-path>` to `<new-path>` before patching metadata.
* If `<old-path>` does not exist and `<new-path>` exists, it assumes the folder was already moved.
* If both paths exist, it aborts instead of guessing.
* If neither path exists, it aborts unless `--force` is used.
* Before moving or patching anything, it requires the old path to exist in functional Codex metadata targets.

Use `--force` only for intentional metadata-only repair.

## What gets patched?

### SQLite databases

The tool scans candidate SQLite / DB files under `~/.codex` and selects databases by schema instead of hardcoding one path.

It patches matching databases that contain a `threads` table and still reference the old workspace path.

Updated fields:

* `threads.cwd`
* `threads.sandbox_policy`

This matters because Codex may keep more than one `state_5.sqlite` database.

Observed examples:

```text
~/.codex/state_5.sqlite
~/.codex/sqlite/state_5.sqlite
```

The active Codex Desktop app-server may use the database under `~/.codex/sqlite/`, while older or legacy state may exist at the top level. So the tool discovers databases by schema and only patches the ones that actually contain functional references to the old path. Humanity survives another avoidable ambiguity.

### JSONL session metadata

The tool patches Codex session metadata in:

```text
~/.codex/sessions/**/*.jsonl
~/.codex/archived_sessions/**/*.jsonl
```

It updates metadata records such as:

* `session_meta.payload.cwd`
* `turn_context.payload.cwd`
* path strings inside those metadata records

It does not rewrite arbitrary transcript text just because the old path appears in a chat message or tool output.

### `config.toml`

The tool performs exact path replacement in:

```text
~/.codex/config.toml
```

### `.codex-global-state.json`

The tool updates selected workspace-related keys in:

```text
~/.codex/.codex-global-state.json
```

Updated keys:

* `electron-saved-workspace-roots`
* `project-order`
* `active-workspace-roots`

It intentionally leaves `prompt-history` untouched.

## What does not get patched?

The tool does not patch:

* `~/.codex/session_index.jsonl`
* `.codex-global-state.json` `prompt-history`
* arbitrary transcript text
* projectless sessions unless their path is explicitly passed
* application data that does not contain functional workspace references

After a successful run, raw old-path hits may still appear in session transcripts. That is usually fine. The important part is that functional metadata references are gone.

## Verification

At the end of each run, the tool reports remaining old-path references.

Important lines:

```text
SQLite DB functional old path rows:
  <CODEX_DIR>/sqlite/state_5.sqlite: 0
  <CODEX_DIR>/state_5.sqlite: 0
config.toml old path hits                  : 0
global-state functional old path hits      : 0
session_index old path hits                : 0
```

Raw transcript hits can remain:

```text
sessions jsonl files with old path         : <N> files / <N> hits
```

Those are usually old chat text or tool output, not live project routing metadata.

## Known lesson from testing

The first implementation only patched the top-level database:

```text
~/.codex/state_5.sqlite
```

That made some checks look correct, but Codex Desktop still showed an empty chat list for the moved project. The actual active Desktop state was in:

```text
~/.codex/sqlite/state_5.sqlite
```

The fix was to stop assuming a single authoritative database path and instead discover SQLite databases by schema.

Current behavior:

* scan candidate `.sqlite` / `.db` files under `~/.codex`
* keep only databases with a `threads` table
* count rows that still reference the old path
* patch only databases with functional old-path rows
* verify each database separately

## Files

```text
codex-path-remap.sh
install-codex-path-remap.fish
python/codex-paths.py
python/codex-sqlite-patch.py
python/codex-jsonl-patch.py
python/codex-text-patch.py
python/codex-global-state-patch.py
python/codex-target-counts.py
python/codex-verify.py
```

## Acknowledgements

This project was informed by prior migration-script approaches, including:

```text
https://gist.githubusercontent.com/ravikanchikare/613ec7934b4c5736acea2914dfccd067/raw/migrate-project.sh
```

## Warning

This tool edits local Codex metadata. It is designed to be cautious, backed up, and dry-run friendly, but it is still modifying application state.

Run `--dry-run` first. Keep Codex closed while patching. Back up `~/.codex` if you are nervous. The machine will not become more merciful just because the file names look familiar.

# Changelog

All notable changes to PeachTree-standalone are documented in this file.

## [Unreleased]

## [0.4.0] - 2026-12-28

### Added
- `peachtree --version` prints `peachtree 0.4.0`, matching the v0.4.0 release. The package version in `pyproject.toml` and `src.__version__` are updated to 0.4.0, and `src.__version__` is the single source used by the CLI.
- `peachtree stats [--json]` shows total commands, unique commands, frequent patterns, and the top 5 patterns.
- `peachtree import [--history FILE] [--limit N] [--json]` imports commands from a bash history file (default `~/.bash_history`) through the existing `import_bash_history` helper.
- Optional TOML config file (`--config PATH`, `$PEACHTREE_CONFIG`, or `~/.peachtree/config.toml`) with `db`, `tools_dir`, `recent_limit`, `predict_limit`, and `suggest_min_frequency`. CLI flags override the config, which overrides built-in defaults. Keys may be top-level or under a `[peachtree]` table.
- `peachtree config [--json]` shows the effective configuration and where each value comes from.
- `peachtree generate --force` to overwrite an existing tool or installer script.

### Changed
- `peachtree generate` now refuses to overwrite an existing tool script or `install_tools.sh` and exits 2 with a hint to use `--force`. `--dry-run` is unaffected.

### Fixed
- Invalid config files (bad TOML, unknown keys, wrong types, out-of-range values, missing explicit config) now exit 2 with a clear error instead of being ignored.
- Database problems such as a `--db` path that is a directory, a file that is not a SQLite database, or an unwritable parent path now exit 2 with an `Error:` message instead of a traceback.
- A missing history file for `peachtree import` exits 2 with an error.

## [0.3.0]

- Round 1: hardened `CommandTracker` and `ToolGenerator`, added unit tests, expanded CI with ruff and pytest.
- Round 2: added the `peachtree` CLI with `track`, `recent`, `predict`, `suggest`, and `generate` subcommands, `pyproject.toml`, and CLI tests.

"""PeachTree OS command-line interface."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import tomllib
from collections.abc import Sequence
from pathlib import Path

from src import __version__
from src.ai_engine.command_tracker import CommandTracker, import_bash_history
from src.tools.tool_generator import ToolGenerator

DEFAULT_DB_PATH = "~/.peachtree/commands.db"
DEFAULT_TOOLS_DIR = "~/.peachtree/tools"
DEFAULT_CONFIG_PATH = "~/.peachtree/config.toml"
CONFIG_ENV_VAR = "PEACHTREE_CONFIG"

# Config keys -> (expected type, built-in default)
CONFIG_KEYS: dict[str, tuple[type, object]] = {
    "db": (str, DEFAULT_DB_PATH),
    "tools_dir": (str, DEFAULT_TOOLS_DIR),
    "recent_limit": (int, 10),
    "predict_limit": (int, 5),
    "suggest_min_frequency": (int, 3),
}


class ConfigError(ValueError):
    """Raised when the PeachTree config file cannot be used."""


def resolve_config_path(explicit: str | None = None) -> tuple[Path, bool]:
    """Return (config path, required). Precedence: --config, $PEACHTREE_CONFIG, default path."""
    if explicit:
        return Path(explicit).expanduser(), True
    env_value = os.environ.get(CONFIG_ENV_VAR)
    if env_value:
        return Path(env_value).expanduser(), True
    return Path(DEFAULT_CONFIG_PATH).expanduser(), False


def load_config(explicit: str | None = None) -> tuple[dict[str, object], Path | None]:
    """Load and validate the TOML config. Returns (values, path actually loaded)."""
    path, required = resolve_config_path(explicit)
    if not path.exists():
        if required:
            raise ConfigError(f"config file not found: {path}")
        return {}, None
    if path.is_dir():
        raise ConfigError(f"config path is a directory, not a file: {path}")
    try:
        # utf-8-sig drops a leading byte-order mark, which tomllib would otherwise reject.
        data = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"invalid TOML in config {path}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ConfigError(f"config {path} is not valid UTF-8: {exc}") from exc
    except OSError as exc:
        raise ConfigError(f"cannot read config {path}: {exc}") from exc

    section = data.get("peachtree", data)
    if not isinstance(section, dict):
        raise ConfigError(f"[peachtree] in {path} must be a table")
    if "peachtree" in data:
        extra_top = sorted(set(data) - {"peachtree"})
        if extra_top:
            raise ConfigError(
                f"unexpected top-level key(s) in {path} beside [peachtree]: {', '.join(extra_top)}"
            )

    unknown = sorted(set(section) - set(CONFIG_KEYS))
    if unknown:
        raise ConfigError(
            f"unknown config key(s) in {path}: {', '.join(unknown)} "
            f"(supported: {', '.join(CONFIG_KEYS)})"
        )
    values: dict[str, object] = {}
    for key, value in section.items():
        expected, _default = CONFIG_KEYS[key]
        if expected is int:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ConfigError(f"config key '{key}' in {path} must be an integer")
            minimum = 0 if key in {"recent_limit", "predict_limit"} else 1
            if value < minimum:
                raise ConfigError(f"config key '{key}' in {path} must be >= {minimum}")
        elif not isinstance(value, str) or not value.strip():
            raise ConfigError(f"config key '{key}' in {path} must be a non-empty string")
        values[key] = value
    return values, path


def _pick(cli_value, config: dict[str, object], key: str):
    """CLI flag wins over config file, which wins over the built-in default."""
    if cli_value is not None:
        return cli_value
    if key in config:
        return config[key]
    return CONFIG_KEYS[key][1]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="peachtree",
        description="PeachTree OS CLI — track shell history, predict commands, and generate reusable bash tools.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--config",
        default=None,
        help="TOML config file (default: $PEACHTREE_CONFIG or ~/.peachtree/config.toml)",
    )
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    # track
    p_track = subparsers.add_parser("track", help="Log a command into the PeachTree SQLite database")
    p_track.add_argument("command", help="Shell command string to record")
    p_track.add_argument("--exit-code", type=int, default=0, help="Command exit status (default: 0)")
    p_track.add_argument("--duration-ms", type=int, default=0, help="Execution time in milliseconds (default: 0)")
    p_track.add_argument("--db", default=None, help=f"SQLite DB path (default: {DEFAULT_DB_PATH}, or 'db' in config)")

    # recent
    p_recent = subparsers.add_parser("recent", help="Show most recently logged commands")
    p_recent.add_argument(
        "--limit", type=int, default=None, help="Maximum commands to display (default: 10, or 'recent_limit' in config)"
    )
    p_recent.add_argument("--json", dest="as_json", action="store_true", help="Output JSON")
    p_recent.add_argument("--db", default=None, help=f"SQLite DB path (default: {DEFAULT_DB_PATH}, or 'db' in config)")

    # predict
    p_predict = subparsers.add_parser("predict", help="Predict likely next commands matching a prefix")
    p_predict.add_argument("prefix", nargs="?", default="", help="Optional command prefix to match")
    p_predict.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum predictions to display (default: 5, or 'predict_limit' in config)",
    )
    p_predict.add_argument("--json", dest="as_json", action="store_true", help="Output JSON")
    p_predict.add_argument("--db", default=None, help=f"SQLite DB path (default: {DEFAULT_DB_PATH}, or 'db' in config)")

    # suggest
    p_suggest = subparsers.add_parser("suggest", help="Suggest reusable shell tools from recurring patterns")
    p_suggest.add_argument(
        "--min-frequency",
        type=int,
        default=None,
        help="Minimum pattern count (default: 3, or 'suggest_min_frequency' in config)",
    )
    p_suggest.add_argument("--json", dest="as_json", action="store_true", help="Output JSON")
    p_suggest.add_argument("--db", default=None, help=f"SQLite DB path (default: {DEFAULT_DB_PATH}, or 'db' in config)")

    # generate
    p_gen = subparsers.add_parser("generate", help="Generate a reusable bash tool from a command pattern")
    p_gen.add_argument("pattern", help="Command pattern to wrap in a bash tool")
    p_gen.add_argument("--frequency", type=int, default=5, help="Recorded usage frequency metadata (default: 5)")
    p_gen.add_argument(
        "--output-dir",
        default=None,
        help=f"Output directory (default: {DEFAULT_TOOLS_DIR}, or 'tools_dir' in config)",
    )
    p_gen.add_argument("--dry-run", action="store_true", help="Preview generated script without writing files")
    p_gen.add_argument("--force", action="store_true", help="Overwrite an existing tool or installer script")
    p_gen.add_argument("--installer", action="store_true", help="Also generate install_tools.sh beside output-dir")
    p_gen.add_argument("--json", dest="as_json", action="store_true", help="Output JSON")

    # stats
    p_stats = subparsers.add_parser("stats", help="Show summary statistics for recorded commands")
    p_stats.add_argument("--json", dest="as_json", action="store_true", help="Output JSON")
    p_stats.add_argument("--db", default=None, help=f"SQLite DB path (default: {DEFAULT_DB_PATH}, or 'db' in config)")

    # import
    p_import = subparsers.add_parser("import", help="Import commands from a bash history file")
    p_import.add_argument("--history", default=None, help="Bash history file (default: ~/.bash_history)")
    p_import.add_argument("--limit", type=int, default=100, help="Import at most the last N lines (default: 100)")
    p_import.add_argument(
        "--skip-duplicates",
        action="store_true",
        help="Do not import commands that are already recorded in the database",
    )
    p_import.add_argument("--json", dest="as_json", action="store_true", help="Output JSON")
    p_import.add_argument("--db", default=None, help=f"SQLite DB path (default: {DEFAULT_DB_PATH}, or 'db' in config)")

    # config
    p_config = subparsers.add_parser(
        "config", help="Show the effective configuration and where each value comes from"
    )
    p_config.add_argument("--json", dest="as_json", action="store_true", help="Output JSON")

    return parser


def _cmd_track(args: argparse.Namespace) -> int:
    if args.duration_ms < 0:
        print("Error: --duration-ms must be >= 0", file=sys.stderr)
        return 2
    with CommandTracker(args.db) as tracker:
        logged = tracker.log_command(
            args.command,
            exit_code=args.exit_code,
            duration_ms=args.duration_ms,
        )
    if not logged:
        print("Error: command must not be empty", file=sys.stderr)
        return 2
    print(f"Tracked: {args.command.strip()}")
    return 0


def _cmd_recent(args: argparse.Namespace) -> int:
    args.limit = _pick(args.limit, args.config_values, "recent_limit")
    if args.limit < 0:
        print("Error: --limit must be >= 0", file=sys.stderr)
        return 2
    with CommandTracker(args.db) as tracker:
        commands = tracker.get_recent_commands(limit=args.limit)
    if args.as_json:
        print(json.dumps({"commands": commands, "count": len(commands)}, indent=2))
    else:
        if not commands:
            print("No commands recorded yet.")
        for idx, cmd in enumerate(commands, start=1):
            print(f"{idx}. {cmd}")
    return 0


def _cmd_predict(args: argparse.Namespace) -> int:
    args.limit = _pick(args.limit, args.config_values, "predict_limit")
    if args.limit < 0:
        print("Error: --limit must be >= 0", file=sys.stderr)
        return 2
    with CommandTracker(args.db) as tracker:
        predictions = tracker.predict_next_command(partial=args.prefix, limit=args.limit)
    if args.as_json:
        print(json.dumps({"prefix": args.prefix, "predictions": predictions}, indent=2))
    else:
        if not predictions:
            print("No matching predictions.")
        for idx, pred in enumerate(predictions, start=1):
            print(f"{idx}. {pred}")
    return 0


def _cmd_suggest(args: argparse.Namespace) -> int:
    args.min_frequency = _pick(args.min_frequency, args.config_values, "suggest_min_frequency")
    if args.min_frequency < 1:
        print("Error: --min-frequency must be >= 1", file=sys.stderr)
        return 2
    generator = ToolGenerator(create_dir=False)
    with CommandTracker(args.db) as tracker:
        patterns = tracker.get_frequent_patterns(min_frequency=args.min_frequency)
    suggestions = [
        {
            "pattern": pattern,
            "frequency": freq,
            "tool_name": generator.generate_tool_name(pattern),
            "recommended": generator.should_generate_tool(pattern, freq),
        }
        for pattern, freq in patterns
    ]
    if args.as_json:
        print(json.dumps({"suggestions": suggestions, "count": len(suggestions)}, indent=2))
    else:
        if not suggestions:
            print(f"No patterns found with frequency >= {args.min_frequency}.")
        for item in suggestions:
            marker = "*" if item["recommended"] else " "
            print(f"[{marker}] {item['frequency']:3d}x  {item['pattern']}  ->  {item['tool_name']}")
    return 0


def _cmd_generate(args: argparse.Namespace) -> int:
    if args.frequency < 1:
        print("Error: --frequency must be >= 1", file=sys.stderr)
        return 2
    args.output_dir = _pick(args.output_dir, args.config_values, "tools_dir")
    generator = ToolGenerator(output_dir=args.output_dir, create_dir=not args.dry_run)
    try:
        tool_name, code = generator.generate_tool(args.pattern, args.frequency)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    target_path = Path(generator.output_dir) / f"{tool_name}.sh"
    installer_path = Path(generator.output_dir).parent / "install_tools.sh"
    installer_code = generator.generate_installer([tool_name]) if args.installer else None

    if not args.dry_run and not args.force:
        candidates = [target_path]
        if installer_code is not None:
            candidates.append(installer_path)
        existing = [pth for pth in candidates if pth.exists()]
        if existing:
            joined = ", ".join(str(pth) for pth in existing)
            print(
                f"Error: refusing to overwrite existing file(s): {joined} (use --force to overwrite)",
                file=sys.stderr,
            )
            return 2

    if args.dry_run:
        if args.as_json:
            payload = {
                "dry_run": True,
                "tool_name": tool_name,
                "path": str(target_path),
                "script": code,
            }
            if installer_code is not None:
                payload["installer_path"] = str(installer_path)
                payload["installer_script"] = installer_code
            print(json.dumps(payload, indent=2))
        else:
            print(f"[dry-run] Tool: {tool_name}")
            print(f"[dry-run] Target: {target_path}")
            print(code)
            if installer_code is not None:
                print(f"[dry-run] Installer: {installer_path}")
        return 0

    saved_path = generator.save_tool(tool_name, code)
    written_installer: Path | None = None
    if installer_code is not None:
        installer_path.parent.mkdir(parents=True, exist_ok=True)
        installer_path.write_text(installer_code, encoding="utf-8")
        installer_path.chmod(0o755)
        written_installer = installer_path

    if args.as_json:
        payload = {
            "dry_run": False,
            "tool_name": tool_name,
            "path": str(saved_path),
        }
        if written_installer is not None:
            payload["installer_path"] = str(written_installer)
        print(json.dumps(payload, indent=2))
    else:
        print(f"Generated tool '{tool_name}' at {saved_path}")
        if written_installer is not None:
            print(f"Generated installer at {written_installer}")
    return 0


def _cmd_stats(args: argparse.Namespace) -> int:
    with CommandTracker(args.db) as tracker:
        stats = tracker.get_command_stats()
        top = tracker.get_frequent_patterns(min_frequency=1)[:5]
    payload = {**stats, "top_patterns": [{"pattern": ptn, "frequency": freq} for ptn, freq in top]}
    if args.as_json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"Total commands:    {stats['total_commands']}")
        print(f"Unique commands:   {stats['unique_commands']}")
        print(f"Frequent patterns: {stats['frequent_patterns']}")
        if top:
            print("Top patterns:")
            for ptn, freq in top:
                print(f"  [{freq:3d}x] {ptn}")
    return 0


def _cmd_import(args: argparse.Namespace) -> int:
    if args.limit < 0:
        print("Error: --limit must be >= 0", file=sys.stderr)
        return 2
    history_path = Path(args.history).expanduser() if args.history else Path.home() / ".bash_history"
    if history_path.is_dir():
        print(f"Error: bash history path is a directory, not a file: {history_path}", file=sys.stderr)
        return 2
    if not history_path.is_file():
        print(f"Error: bash history file not found: {history_path}", file=sys.stderr)
        return 2
    with CommandTracker(args.db) as tracker:
        imported = import_bash_history(
            tracker,
            limit=args.limit,
            history_file=history_path,
            skip_duplicates=args.skip_duplicates,
        )
    if args.as_json:
        payload: dict[str, object] = {"history": str(history_path), "imported": imported}
        if args.skip_duplicates:
            payload["skip_duplicates"] = True
        print(json.dumps(payload, indent=2))
    else:
        print(f"Imported {imported} command(s) from {history_path}")
    return 0


def _cmd_config(args: argparse.Namespace) -> int:
    config = args.config_values
    loaded = args.config_loaded
    effective: dict[str, object] = {}
    sources: dict[str, str] = {}
    for key in CONFIG_KEYS:
        if key in config:
            effective[key] = config[key]
            sources[key] = str(loaded)
        else:
            effective[key] = CONFIG_KEYS[key][1]
            sources[key] = "default"
    if args.as_json:
        print(
            json.dumps(
                {"config_file": str(loaded) if loaded else None, "values": effective, "sources": sources},
                indent=2,
            )
        )
    else:
        print(f"Config file: {loaded if loaded else '(none loaded)'}")
        for key in CONFIG_KEYS:
            print(f"  {key} = {effective[key]!r}  ({sources[key]})")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        config_values, loaded = load_config(args.config)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    args.config_values = config_values
    args.config_loaded = loaded
    if hasattr(args, "db"):
        args.db = _pick(args.db, config_values, "db")

    dispatch = {
        "track": _cmd_track,
        "recent": _cmd_recent,
        "predict": _cmd_predict,
        "suggest": _cmd_suggest,
        "generate": _cmd_generate,
        "stats": _cmd_stats,
        "import": _cmd_import,
        "config": _cmd_config,
    }
    try:
        return dispatch[args.subcommand](args)
    except sqlite3.DatabaseError as exc:
        print(f"Error: cannot use database {getattr(args, 'db', '')}: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        target = exc.filename or getattr(args, "db", "")
        print(f"Error: {exc.strerror or exc}: {target}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

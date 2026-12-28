"""PeachTree OS command-line interface."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from src.ai_engine.command_tracker import CommandTracker
from src.tools.tool_generator import ToolGenerator

DEFAULT_DB_PATH = "~/.peachtree/commands.db"
DEFAULT_TOOLS_DIR = "~/.peachtree/tools"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="peachtree",
        description="PeachTree OS CLI — track shell history, predict commands, and generate reusable bash tools.",
    )
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    # track
    p_track = subparsers.add_parser("track", help="Log a command into the PeachTree SQLite database")
    p_track.add_argument("command", help="Shell command string to record")
    p_track.add_argument("--exit-code", type=int, default=0, help="Command exit status (default: 0)")
    p_track.add_argument("--duration-ms", type=int, default=0, help="Execution time in milliseconds (default: 0)")
    p_track.add_argument("--db", default=DEFAULT_DB_PATH, help=f"SQLite DB path (default: {DEFAULT_DB_PATH})")

    # recent
    p_recent = subparsers.add_parser("recent", help="Show most recently logged commands")
    p_recent.add_argument("--limit", type=int, default=10, help="Maximum commands to display (default: 10)")
    p_recent.add_argument("--json", dest="as_json", action="store_true", help="Output JSON")
    p_recent.add_argument("--db", default=DEFAULT_DB_PATH, help=f"SQLite DB path (default: {DEFAULT_DB_PATH})")

    # predict
    p_predict = subparsers.add_parser("predict", help="Predict likely next commands matching a prefix")
    p_predict.add_argument("prefix", nargs="?", default="", help="Optional command prefix to match")
    p_predict.add_argument("--limit", type=int, default=5, help="Maximum predictions to display (default: 5)")
    p_predict.add_argument("--json", dest="as_json", action="store_true", help="Output JSON")
    p_predict.add_argument("--db", default=DEFAULT_DB_PATH, help=f"SQLite DB path (default: {DEFAULT_DB_PATH})")

    # suggest
    p_suggest = subparsers.add_parser("suggest", help="Suggest reusable shell tools from recurring patterns")
    p_suggest.add_argument("--min-frequency", type=int, default=3, help="Minimum pattern count (default: 3)")
    p_suggest.add_argument("--json", dest="as_json", action="store_true", help="Output JSON")
    p_suggest.add_argument("--db", default=DEFAULT_DB_PATH, help=f"SQLite DB path (default: {DEFAULT_DB_PATH})")

    # generate
    p_gen = subparsers.add_parser("generate", help="Generate a reusable bash tool from a command pattern")
    p_gen.add_argument("pattern", help="Command pattern to wrap in a bash tool")
    p_gen.add_argument("--frequency", type=int, default=5, help="Recorded usage frequency metadata (default: 5)")
    p_gen.add_argument("--output-dir", default=DEFAULT_TOOLS_DIR, help=f"Output directory (default: {DEFAULT_TOOLS_DIR})")
    p_gen.add_argument("--dry-run", action="store_true", help="Preview generated script without writing files")
    p_gen.add_argument("--installer", action="store_true", help="Also generate install_tools.sh beside output-dir")
    p_gen.add_argument("--json", dest="as_json", action="store_true", help="Output JSON")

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
    generator = ToolGenerator(output_dir=args.output_dir, create_dir=not args.dry_run)
    try:
        tool_name, code = generator.generate_tool(args.pattern, args.frequency)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    target_path = Path(generator.output_dir) / f"{tool_name}.sh"
    installer_path = Path(generator.output_dir).parent / "install_tools.sh"
    installer_code = generator.generate_installer([tool_name]) if args.installer else None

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


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    dispatch = {
        "track": _cmd_track,
        "recent": _cmd_recent,
        "predict": _cmd_predict,
        "suggest": _cmd_suggest,
        "generate": _cmd_generate,
    }
    return dispatch[args.subcommand](args)


if __name__ == "__main__":
    raise SystemExit(main())

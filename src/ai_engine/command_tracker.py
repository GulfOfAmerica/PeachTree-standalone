#!/usr/bin/env python3
"""
PeachTree OS - Command History Tracker
Monitors bash history and learns patterns.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Self


def _escape_like(value: str) -> str:
    """Escape SQLite LIKE wildcard characters."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class CommandTracker:
    """Tracks command history and detects patterns."""

    def __init__(self, db_path: str | Path = "~/.peachtree/commands.db"):
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self._init_db()

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self.conn.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def _init_db(self) -> None:
        """Initialize database schema."""
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS commands (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                command TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                exit_code INTEGER,
                duration_ms INTEGER
            )
        """)

        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS patterns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pattern TEXT NOT NULL UNIQUE,
                frequency INTEGER DEFAULT 1,
                last_seen TEXT,
                suggested_tool_name TEXT
            )
        """)
        self.conn.commit()

    def log_command(self, command: str, exit_code: int = 0, duration_ms: int = 0) -> bool:
        """Log a non-empty command to the database. Returns True if logged."""
        cleaned = (command or "").strip()
        if not cleaned:
            return False

        timestamp = datetime.now().isoformat()
        self.conn.execute(
            "INSERT INTO commands (command, timestamp, exit_code, duration_ms) VALUES (?, ?, ?, ?)",
            (cleaned, timestamp, exit_code, duration_ms),
        )
        self.conn.commit()

        # Update pattern frequency
        self._update_pattern(cleaned)
        return True

    def _update_pattern(self, command: str) -> None:
        """Update pattern frequency."""
        normalized = self._normalize_command(command)
        now = datetime.now().isoformat()

        cursor = self.conn.execute(
            "SELECT frequency FROM patterns WHERE pattern = ?",
            (normalized,),
        )
        row = cursor.fetchone()

        if row:
            self.conn.execute(
                "UPDATE patterns SET frequency = frequency + 1, last_seen = ? WHERE pattern = ?",
                (now, normalized),
            )
        else:
            self.conn.execute(
                "INSERT INTO patterns (pattern, last_seen) VALUES (?, ?)",
                (normalized, now),
            )
        self.conn.commit()

    def _normalize_command(self, command: str) -> str:
        """Normalize command by keeping command structure, operators, and flags."""
        parts = command.split()
        if not parts:
            return command

        normalized_parts = [parts[0]]
        for part in parts[1:]:
            if part in {"|", "&&", "||", ">", ">>", "<", ";"} or part.startswith("-"):
                normalized_parts.append(part)

        return " ".join(normalized_parts)

    def get_frequent_patterns(self, min_frequency: int = 3) -> list[tuple[str, int]]:
        """Get command patterns that occur frequently."""
        cursor = self.conn.execute(
            "SELECT pattern, frequency FROM patterns WHERE frequency >= ? ORDER BY frequency DESC, pattern ASC",
            (min_frequency,),
        )
        return cursor.fetchall()

    def has_command(self, command: str) -> bool:
        """Return True if the exact (stripped) command is already recorded."""
        cleaned = (command or "").strip()
        if not cleaned:
            return False
        row = self.conn.execute(
            "SELECT 1 FROM commands WHERE command = ? LIMIT 1",
            (cleaned,),
        ).fetchone()
        return row is not None

    def get_recent_commands(self, limit: int = 10) -> list[str]:
        """Get most recent commands in reverse chronological order."""
        if limit <= 0:
            return []
        cursor = self.conn.execute(
            "SELECT command FROM commands ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        return [row[0] for row in cursor.fetchall()]

    def predict_next_command(self, partial: str = "", limit: int = 5) -> list[str]:
        """Predict next command based on history."""
        if limit <= 0:
            return []
        if not partial:
            cursor = self.conn.execute(
                "SELECT command FROM commands GROUP BY command ORDER BY COUNT(*) DESC, MAX(id) DESC LIMIT ?",
                (limit,),
            )
            return [row[0] for row in cursor.fetchall()]

        escaped = _escape_like(partial)
        cursor = self.conn.execute(
            "SELECT command FROM commands WHERE command LIKE ? ESCAPE '\\' "
            "GROUP BY command ORDER BY COUNT(*) DESC, MAX(id) DESC LIMIT ?",
            (f"{escaped}%", limit),
        )
        return [row[0] for row in cursor.fetchall()]

    def get_command_stats(self) -> dict[str, int]:
        """Get overall command statistics."""
        cursor = self.conn.execute("SELECT COUNT(*) FROM commands")
        total = cursor.fetchone()[0]

        cursor = self.conn.execute("SELECT COUNT(DISTINCT command) FROM commands")
        unique = cursor.fetchone()[0]

        cursor = self.conn.execute("SELECT COUNT(*) FROM patterns WHERE frequency >= 3")
        patterns = cursor.fetchone()[0]

        return {
            "total_commands": total,
            "unique_commands": unique,
            "frequent_patterns": patterns,
        }


_ZSH_EXTENDED_RE = re.compile(r"^: \d+:\d+;(.*)$")


def strip_zsh_history_prefix(line: str) -> str:
    """Return the command from a zsh EXTENDED_HISTORY line (': <start>:<elapsed>;<command>').

    Lines that do not use that format are returned unchanged.
    """
    match = _ZSH_EXTENDED_RE.match(line)
    return match.group(1).strip() if match else line


def import_bash_history(
    tracker: CommandTracker,
    limit: int = 100,
    history_file: Path | str | None = None,
    skip_duplicates: bool = False,
) -> int:
    """Import commands from a bash history file.

    With skip_duplicates=True, a command already stored in the database (or already
    imported earlier in this run) is not logged again.
    """
    if limit <= 0:
        return 0

    path = Path(history_file).expanduser() if history_file is not None else Path.home() / ".bash_history"

    if not path.exists():
        print(f"⚠️  Bash history not found at {path}")
        return 0

    # utf-8-sig drops a leading byte-order mark so it does not become part of the first command.
    with open(path, encoding="utf-8-sig", errors="ignore") as f:
        lines = f.readlines()

    recent_commands = lines[-limit:] if len(lines) > limit else lines

    imported = 0
    seen: set[str] = set()
    for cmd in recent_commands:
        cmd = strip_zsh_history_prefix(cmd.strip())
        if not cmd or cmd.startswith("#"):
            continue
        if skip_duplicates and (cmd in seen or tracker.has_command(cmd)):
            continue
        if tracker.log_command(cmd):
            imported += 1
            seen.add(cmd)

    return imported


if __name__ == "__main__":
    with CommandTracker() as tracker:
        print("🌳 PeachTree OS - Command Tracker")
        print("=" * 50)

        imported = import_bash_history(tracker, limit=100)
        print(f"✅ Imported {imported} commands from bash history")

        stats = tracker.get_command_stats()
        print("\n📊 Statistics:")
        print(f"   Total commands: {stats['total_commands']}")
        print(f"   Unique commands: {stats['unique_commands']}")
        print(f"   Frequent patterns: {stats['frequent_patterns']}")

        print("\n🔥 Most Frequent Patterns:")
        patterns = tracker.get_frequent_patterns(min_frequency=3)
        for pattern, freq in patterns[:10]:
            print(f"   [{freq:3d}x] {pattern}")

        print("\n🔮 Command Predictions:")
        predictions = tracker.predict_next_command()
        for i, pred in enumerate(predictions, 1):
            print(f"   {i}. {pred}")

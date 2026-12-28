from pathlib import Path

from src.ai_engine.command_tracker import CommandTracker, import_bash_history


def test_log_command_stats_and_recent_order(tmp_path: Path):
    db = tmp_path / "commands.db"
    with CommandTracker(db_path=db) as tracker:
        assert tracker.log_command("   ") is False
        assert tracker.log_command("") is False

        assert tracker.log_command("git status") is True
        assert tracker.log_command("docker ps | grep nginx") is True
        assert tracker.log_command("docker ps | grep redis") is True
        assert tracker.log_command("docker ps | grep api") is True

        stats = tracker.get_command_stats()
        assert stats["total_commands"] == 4
        assert stats["unique_commands"] == 4
        assert stats["frequent_patterns"] == 1

        recent = tracker.get_recent_commands(limit=2)
        assert recent == ["docker ps | grep api", "docker ps | grep redis"]
        assert tracker.get_recent_commands(limit=0) == []

        patterns = tracker.get_frequent_patterns(min_frequency=3)
        assert patterns == [("docker |", 3)]


def test_predict_next_command_escapes_like_wildcards(tmp_path: Path):
    db = tmp_path / "commands.db"
    with CommandTracker(db_path=db) as tracker:
        tracker.log_command("echo 100%_done")
        tracker.log_command("echo 1000_done")
        tracker.log_command("git status")
        tracker.log_command("git status")

        assert tracker.predict_next_command("echo 100%") == ["echo 100%_done"]
        assert tracker.predict_next_command("echo 100_") == []
        assert tracker.predict_next_command()[0] == "git status"


def test_import_bash_history_respects_limit_and_comments(tmp_path: Path):
    hist = tmp_path / ".bash_history"
    hist.write_text("# comment\ngit status\n\nls -la\ndocker ps\n", encoding="utf-8")

    with CommandTracker(db_path=tmp_path / "commands.db") as tracker:
        assert import_bash_history(tracker, limit=0, history_file=hist) == 0
        assert import_bash_history(tracker, limit=2, history_file=hist) == 2
        assert tracker.get_recent_commands(limit=5) == ["docker ps", "ls -la"]

    with CommandTracker(db_path=tmp_path / "missing.db") as tracker:
        assert import_bash_history(tracker, limit=10, history_file=tmp_path / "nope") == 0

"""Round 4 tests: history import cleanup, duplicate skipping, and config encoding errors."""

import json
from pathlib import Path

import pytest

from src.ai_engine.command_tracker import CommandTracker, strip_zsh_history_prefix
from src.peachtree_cli import main


@pytest.fixture(autouse=True)
def isolated_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PEACHTREE_CONFIG", raising=False)
    return home


def _recent(db: Path, capsys) -> list[str]:
    assert main(["recent", "--json", "--limit", "50", "--db", str(db)]) == 0
    return json.loads(capsys.readouterr().out)["commands"]


def test_import_strips_utf8_bom_from_history(tmp_path: Path, capsys):
    db = tmp_path / "c.db"
    history = tmp_path / "history"
    history.write_bytes(b"\xef\xbb\xbfgit diff\nls\n")
    assert main(["import", "--history", str(history), "--db", str(db)]) == 0
    capsys.readouterr()
    assert _recent(db, capsys) == ["ls", "git diff"]


def test_import_reads_zsh_extended_history(tmp_path: Path, capsys):
    db = tmp_path / "c.db"
    history = tmp_path / "history"
    history.write_text(
        ": 1700000000:0;echo hi\n: 1700000005:12;git status\n: not a timestamp; keep\nplain command\n",
        encoding="utf-8",
    )
    assert main(["import", "--history", str(history), "--db", str(db)]) == 0
    capsys.readouterr()
    assert _recent(db, capsys) == [
        "plain command",
        ": not a timestamp; keep",
        "git status",
        "echo hi",
    ]


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (": 1700000000:0;echo hi", "echo hi"),
        (": 1:0;", ""),
        ("echo : 1:0;x", "echo : 1:0;x"),
        (": 1:0: echo", ": 1:0: echo"),
        ("ls -la", "ls -la"),
    ],
)
def test_strip_zsh_history_prefix(line: str, expected: str):
    assert strip_zsh_history_prefix(line) == expected


def test_import_skip_duplicates(tmp_path: Path, capsys):
    db = tmp_path / "c.db"
    history = tmp_path / "history"
    history.write_text("git status\nls\ngit status\n", encoding="utf-8")

    assert main(["import", "--history", str(history), "--db", str(db)]) == 0
    assert "Imported 3" in capsys.readouterr().out

    # Default behavior still re-imports everything.
    assert main(["import", "--history", str(history), "--db", str(db)]) == 0
    assert "Imported 3" in capsys.readouterr().out

    assert main(["import", "--history", str(history), "--skip-duplicates", "--json", "--db", str(db)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["imported"] == 0
    assert payload["skip_duplicates"] is True

    history.write_text("git status\npwd\npwd\n", encoding="utf-8")
    assert main(["import", "--history", str(history), "--skip-duplicates", "--db", str(db)]) == 0
    assert "Imported 1" in capsys.readouterr().out

    with CommandTracker(db) as tracker:
        stats = tracker.get_command_stats()
        assert stats["total_commands"] == 7
        assert tracker.has_command("pwd")
        assert tracker.has_command("  pwd  ")
        assert not tracker.has_command("whoami")
        assert not tracker.has_command("   ")


def test_import_directory_history_path_error(tmp_path: Path, capsys):
    directory = tmp_path / "hdir"
    directory.mkdir()
    assert main(["import", "--history", str(directory), "--db", str(tmp_path / "c.db")]) == 2
    assert "is a directory, not a file" in capsys.readouterr().err


def test_config_with_utf8_bom_loads(tmp_path: Path, capsys):
    cfg = tmp_path / "config.toml"
    cfg.write_bytes(b"\xef\xbb\xbf[peachtree]\nrecent_limit = 2\n")
    assert main(["--config", str(cfg), "config", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["values"]["recent_limit"] == 2


def test_config_invalid_utf8_is_friendly_error(tmp_path: Path, capsys):
    cfg = tmp_path / "config.toml"
    cfg.write_bytes(b"recent_limit = 2\n\xff\n")
    assert main(["--config", str(cfg), "config"]) == 2
    err = capsys.readouterr().err
    assert err.startswith("Error: config")
    assert "not valid UTF-8" in err

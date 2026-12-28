from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from src import __version__
from src.peachtree_cli import main

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def isolated_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PEACHTREE_CONFIG", raising=False)
    return home


def _write_config(home: Path, text: str) -> Path:
    cfg_dir = home / ".peachtree"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    path = cfg_dir / "config.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_version_flag_matches_release(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == "peachtree 0.3.0"
    assert __version__ == "0.3.0"
    assert 'version = "0.3.0"' in (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_version_flag_via_module_entrypoint():
    proc = subprocess.run(
        [sys.executable, "-m", "src.peachtree_cli", "--version"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "peachtree 0.3.0"


def test_stats_text_and_json(tmp_path: Path, capsys):
    db = tmp_path / "commands.db"
    for cmd in ("git status", "git status", "docker ps"):
        assert main(["track", cmd, "--db", str(db)]) == 0
    capsys.readouterr()

    assert main(["stats", "--json", "--db", str(db)]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["total_commands"] == 3
    assert data["unique_commands"] == 2
    assert data["top_patterns"][0] == {"pattern": "git", "frequency": 2}

    assert main(["stats", "--db", str(db)]) == 0
    out = capsys.readouterr().out
    assert "Total commands:    3" in out
    assert "[  2x] git" in out


def test_stats_empty_database(tmp_path: Path, capsys):
    assert main(["stats", "--json", "--db", str(tmp_path / "empty.db")]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data == {"total_commands": 0, "unique_commands": 0, "frequent_patterns": 0, "top_patterns": []}


def test_import_history_file(tmp_path: Path, capsys):
    db = tmp_path / "commands.db"
    hist = tmp_path / "bash_history"
    hist.write_text("ls -la\n#1700000000\ngit log\n\n   \ndocker ps\n", encoding="utf-8")
    assert main(["import", "--history", str(hist), "--json", "--db", str(db)]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["imported"] == 3
    assert data["history"] == str(hist)

    assert main(["recent", "--json", "--db", str(db)]) == 0
    assert json.loads(capsys.readouterr().out)["commands"] == ["docker ps", "git log", "ls -la"]


def test_import_respects_limit_and_default_history(isolated_home: Path, tmp_path: Path, capsys):
    (isolated_home / ".bash_history").write_text("one\ntwo\nthree\n", encoding="utf-8")
    db = tmp_path / "commands.db"
    assert main(["import", "--limit", "2", "--db", str(db)]) == 0
    assert "Imported 2 command(s)" in capsys.readouterr().out
    assert main(["recent", "--json", "--db", str(db)]) == 0
    assert json.loads(capsys.readouterr().out)["commands"] == ["three", "two"]


def test_import_errors(tmp_path: Path, capsys):
    db = tmp_path / "commands.db"
    assert main(["import", "--history", str(tmp_path / "missing"), "--db", str(db)]) == 2
    assert "not found" in capsys.readouterr().err
    hist = tmp_path / "h"
    hist.write_text("ls\n", encoding="utf-8")
    assert main(["import", "--history", str(hist), "--limit", "-1", "--db", str(db)]) == 2
    assert "--limit" in capsys.readouterr().err


def test_config_sets_db_and_limits(isolated_home: Path, capsys):
    db = isolated_home / "cfg.db"
    cfg = _write_config(
        isolated_home,
        f'[peachtree]\ndb = "{db}"\nrecent_limit = 1\npredict_limit = 1\n',
    )
    for cmd in ("git status", "git diff", "git status"):
        assert main(["track", cmd]) == 0
    assert db.is_file()
    capsys.readouterr()

    assert main(["recent"]) == 0
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    assert lines == ["1. git status"]

    assert main(["recent", "--limit", "3"]) == 0
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    assert len(lines) == 3

    assert main(["predict", "git", "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)["predictions"]) == 1

    assert main(["config", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["config_file"] == str(cfg)
    assert data["values"]["recent_limit"] == 1
    assert data["sources"]["recent_limit"] == str(cfg)
    assert data["sources"]["tools_dir"] == "default"


def test_config_flat_keys_and_explicit_path(isolated_home: Path, tmp_path: Path, capsys):
    db = tmp_path / "flat.db"
    cfg = tmp_path / "custom.toml"
    cfg.write_text(f'db = "{db}"\n', encoding="utf-8")
    assert main(["--config", str(cfg), "track", "echo hi"]) == 0
    assert db.is_file()
    capsys.readouterr()
    assert main(["--config", str(cfg), "config"]) == 0
    assert str(cfg) in capsys.readouterr().out


def test_config_env_var(isolated_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db = tmp_path / "env.db"
    cfg = tmp_path / "env.toml"
    cfg.write_text(f'db = "{db}"\n', encoding="utf-8")
    monkeypatch.setenv("PEACHTREE_CONFIG", str(cfg))
    assert main(["track", "echo env"]) == 0
    assert db.is_file()


def test_config_tools_dir_for_generate(isolated_home: Path, tmp_path: Path, capsys):
    tools = tmp_path / "cfg-tools"
    _write_config(isolated_home, f'tools_dir = "{tools}"\n')
    assert main(["generate", "git status", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert Path(data["path"]).parent == tools
    assert Path(data["path"]).is_file()


def test_config_suggest_min_frequency(isolated_home: Path, tmp_path: Path, capsys):
    db = tmp_path / "s.db"
    _write_config(isolated_home, "suggest_min_frequency = 2\n")
    for _ in range(2):
        assert main(["track", "git status", "--db", str(db)]) == 0
    capsys.readouterr()
    assert main(["suggest", "--json", "--db", str(db)]) == 0
    assert json.loads(capsys.readouterr().out)["count"] == 1


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("recent_limit = \"x\"\n", "must be an integer"),
        ("recent_limit = true\n", "must be an integer"),
        ("recent_limit = -1\n", "must be >= 0"),
        ("suggest_min_frequency = 0\n", "must be >= 1"),
        ("db = 3\n", "must be a non-empty string"),
        ("tools_dir = \"\"\n", "must be a non-empty string"),
        ("bogus = 1\n", "unknown config key"),
        ("db = [\n", "invalid TOML"),
        ("[peachtree]\ndb = \"a\"\n[other]\nx = 1\n", "unexpected top-level"),
    ],
)
def test_invalid_config_reports_error(isolated_home: Path, capsys, text: str, message: str):
    _write_config(isolated_home, text)
    assert main(["recent"]) == 2
    assert message in capsys.readouterr().err


def test_missing_explicit_config_is_error(isolated_home: Path, tmp_path: Path, monkeypatch, capsys):
    assert main(["--config", str(tmp_path / "nope.toml"), "recent"]) == 2
    assert "config file not found" in capsys.readouterr().err
    monkeypatch.setenv("PEACHTREE_CONFIG", str(tmp_path / "nope2.toml"))
    assert main(["recent"]) == 2
    assert "config file not found" in capsys.readouterr().err


def test_config_path_that_is_directory(isolated_home: Path, tmp_path: Path, capsys):
    assert main(["--config", str(tmp_path), "recent"]) == 2
    assert "directory" in capsys.readouterr().err


def test_database_path_errors_are_friendly(tmp_path: Path, capsys):
    as_dir = tmp_path / "dbdir"
    as_dir.mkdir()
    assert main(["recent", "--db", str(as_dir)]) == 2
    err = capsys.readouterr().err
    assert "cannot use database" in err and "Traceback" not in err

    bad = tmp_path / "bad.db"
    bad.write_text("this is not sqlite", encoding="utf-8")
    assert main(["stats", "--db", str(bad)]) == 2
    assert "not a database" in capsys.readouterr().err

    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    assert main(["recent", "--db", str(blocker / "sub" / "commands.db")]) == 2
    err = capsys.readouterr().err
    assert err.startswith("Error:") and "Traceback" not in err


def test_generate_refuses_overwrite_unless_forced(tmp_path: Path, capsys):
    out_dir = tmp_path / "tools"
    args = ["generate", "git status", "--output-dir", str(out_dir)]
    assert main(args) == 0
    tool = out_dir / "gst.sh"
    tool.write_text("# custom edit\n", encoding="utf-8")
    capsys.readouterr()

    assert main(args) == 2
    assert "refusing to overwrite" in capsys.readouterr().err
    assert tool.read_text(encoding="utf-8") == "# custom edit\n"

    # dry-run never writes, so it is allowed even when the file exists
    assert main([*args, "--dry-run"]) == 0

    assert main([*args, "--force"]) == 0
    assert "Auto-generated by PeachTree OS" in tool.read_text(encoding="utf-8")


def test_generate_installer_overwrite_protection(tmp_path: Path, capsys):
    out_dir = tmp_path / "pt" / "tools"
    out_dir.mkdir(parents=True)
    installer = out_dir.parent / "install_tools.sh"
    installer.write_text("# keep me\n", encoding="utf-8")
    args = ["generate", "git diff", "--output-dir", str(out_dir), "--installer"]
    assert main(args) == 2
    assert "install_tools.sh" in capsys.readouterr().err
    assert installer.read_text(encoding="utf-8") == "# keep me\n"
    assert not (out_dir / "gdiff.sh").exists()
    assert main([*args, "--force"]) == 0
    assert "keep me" not in installer.read_text(encoding="utf-8")

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from src.peachtree_cli import main


def test_track_and_recent_text_and_json(tmp_path: Path, capsys):
    db = tmp_path / "commands.db"
    assert main(["track", "git status", "--exit-code", "0", "--duration-ms", "12", "--db", str(db)]) == 0
    assert main(["track", "docker ps -a", "--db", str(db)]) == 0
    capsys.readouterr()

    assert main(["recent", "--limit", "2", "--json", "--db", str(db)]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["count"] == 2
    assert data["commands"] == ["docker ps -a", "git status"]

    assert main(["recent", "--limit", "1", "--db", str(db)]) == 0
    out = capsys.readouterr().out
    assert "1. docker ps -a" in out


def test_track_rejects_empty_command_and_negative_duration(tmp_path: Path, capsys):
    db = tmp_path / "commands.db"
    assert main(["track", "   ", "--db", str(db)]) == 2
    assert "must not be empty" in capsys.readouterr().err

    assert main(["track", "ls", "--duration-ms", "-5", "--db", str(db)]) == 2
    assert "--duration-ms" in capsys.readouterr().err


def test_predict_prefix_limit_and_json(tmp_path: Path, capsys):
    db = tmp_path / "commands.db"
    for cmd in ("git status", "git status", "git diff", "git log --oneline", "docker ps"):
        assert main(["track", cmd, "--db", str(db)]) == 0
    capsys.readouterr()

    assert main(["predict", "git", "--limit", "2", "--json", "--db", str(db)]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["prefix"] == "git"
    assert data["predictions"][0] == "git status"
    assert len(data["predictions"]) == 2

    # LIKE wildcards in prefix should not match unrelated commands
    assert main(["predict", "%", "--json", "--db", str(db)]) == 0
    assert json.loads(capsys.readouterr().out)["predictions"] == []


def test_suggest_patterns_json_and_text(tmp_path: Path, capsys):
    db = tmp_path / "commands.db"
    for _ in range(5):
        assert main(["track", "docker ps -a | grep Up", "--db", str(db)]) == 0
    for _ in range(2):
        assert main(["track", "git status", "--db", str(db)]) == 0
    capsys.readouterr()

    assert main(["suggest", "--min-frequency", "3", "--json", "--db", str(db)]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["count"] == 1
    item = data["suggestions"][0]
    assert item["frequency"] == 5
    assert item["pattern"] == "docker -a |"
    assert item["tool_name"] == "my-docker"
    assert item["recommended"] is True

    assert main(["suggest", "--min-frequency", "3", "--db", str(db)]) == 0
    assert "my-docker" in capsys.readouterr().out


def test_generate_dry_run_writes_nothing_and_passes_bash_n(tmp_path: Path, capsys):
    out_dir = tmp_path / "nested" / "tools"
    assert (
        main(
            [
                "generate",
                "docker ps -a | grep Up",
                "--frequency",
                "7",
                "--output-dir",
                str(out_dir),
                "--dry-run",
                "--installer",
                "--json",
            ]
        )
        == 0
    )
    data = json.loads(capsys.readouterr().out)
    assert data["dry_run"] is True
    assert data["tool_name"] == "check-docker"
    assert not out_dir.exists()
    assert not (out_dir.parent / "install_tools.sh").exists()

    # Validate generated bash script syntax with bash -n
    proc = subprocess.run(["bash", "-n"], input=data["script"], text=True, capture_output=True, check=False)
    assert proc.returncode == 0, proc.stderr
    proc_inst = subprocess.run(
        ["bash", "-n"], input=data["installer_script"], text=True, capture_output=True, check=False
    )
    assert proc_inst.returncode == 0, proc_inst.stderr


def test_generate_writes_executable_script_and_installer(tmp_path: Path, capsys):
    out_dir = tmp_path / "peachtree" / "tools"
    assert (
        main(
            [
                "generate",
                "kubectl get pods | grep Running",
                "--frequency",
                "6",
                "--output-dir",
                str(out_dir),
                "--installer",
                "--json",
            ]
        )
        == 0
    )
    data = json.loads(capsys.readouterr().out)
    assert data["dry_run"] is False
    tool_path = Path(data["path"])
    installer_path = Path(data["installer_path"])
    assert tool_path.is_file()
    assert installer_path.is_file()
    assert os.access(tool_path, os.X_OK)
    assert os.access(installer_path, os.X_OK)

    for script in (tool_path, installer_path):
        proc = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True, check=False)
        assert proc.returncode == 0, f"bash -n failed for {script}: {proc.stderr}"


def test_generate_rejects_empty_pattern(tmp_path: Path, capsys):
    assert main(["generate", "   ", "--output-dir", str(tmp_path), "--dry-run"]) == 2
    assert "non-empty" in capsys.readouterr().err

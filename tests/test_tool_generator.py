import subprocess
from pathlib import Path

import pytest

from src.tools.tool_generator import ToolGenerator, validate_tool_name


def test_should_generate_tool_thresholds(tmp_path: Path):
    gen = ToolGenerator(output_dir=tmp_path / "tools")
    assert gen.should_generate_tool("docker ps | grep nginx", 5) is True
    assert gen.should_generate_tool("docker ps | grep nginx", 4) is False
    assert gen.should_generate_tool("ls -la", 10) is False
    assert gen.should_generate_tool("git log --oneline -n 20", 6) is True
    assert gen.should_generate_tool("   ", 99) is False


def test_generate_tool_and_bash_syntax_valid(tmp_path: Path):
    gen = ToolGenerator(output_dir=tmp_path / "tools")
    patterns = [
        ("docker ps | grep nginx", 7, "check-docker"),
        ("git status | grep modified", 6, "gst"),
        ("kubectl get pods | grep Running", 5, "k8s-status"),
        ("find . -name '*.py' | grep test", 5, "search-files"),
        ("curl -s http://localhost:8000/health | jq .", 8, "my-curl"),
    ]
    generated_names = []
    for pattern, freq, expected_name in patterns:
        name, code = gen.generate_tool(pattern, freq)
        assert name == expected_name
        path = gen.save_tool(name, code)
        assert path.exists()
        check = subprocess.run(["bash", "-n", str(path)], check=False, capture_output=True, text=True)
        assert check.returncode == 0, check.stderr
        generated_names.append(name)

    installer = gen.generate_installer(generated_names)
    installer_path = tmp_path / "install_tools.sh"
    installer_path.write_text(installer, encoding="utf-8")
    check_inst = subprocess.run(["bash", "-n", str(installer_path)], check=False, capture_output=True, text=True)
    assert check_inst.returncode == 0, check_inst.stderr


def test_validate_and_save_tool_rejects_path_traversal(tmp_path: Path):
    gen = ToolGenerator(output_dir=tmp_path / "tools")
    for bad_name in ["../escape", "foo/bar", "", "   ", "-leading"]:
        with pytest.raises(ValueError):
            validate_tool_name(bad_name)
        with pytest.raises(ValueError):
            gen.save_tool(bad_name, "#!/usr/bin/env bash\n")

    with pytest.raises(ValueError):
        gen.generate_tool("   ", 5)

# 🌳 PeachTree OS

[![CI](https://github.com/GulfOfAmerica/PeachTree-standalone/actions/workflows/ci.yml/badge.svg)](https://github.com/GulfOfAmerica/PeachTree-standalone/actions/workflows/ci.yml)

**The World's First AI-Native Operating System**

An autonomous, self-evolving OS prototype that tracks command history, learns recurring shell workflows, and generates reusable shell tools.

## 📂 Project Structure

- `pyproject.toml` - Package metadata and `peachtree` console script entrypoint
- `src/peachtree_cli.py` - Unified `peachtree` CLI (`track`, `recent`, `predict`, `suggest`, `generate`)
- `src/ai_engine/command_tracker.py` - SQLite-backed command history tracker, pattern normalizer, and next-command predictor
- `src/tools/tool_generator.py` - Shell tool & installer generator from recurring command patterns
- `tests/` - Unit and CLI integration test suite (including `bash -n` validation of generated scripts)
- `demo.sh` - Interactive end-to-end demo script
- `VISION.md` / `GETTING_STARTED.md` - Architecture vision and onboarding notes
- `docs/` - Launch and technical documentation

## 🚀 Quick Start & CLI Usage

Install the `peachtree` CLI locally:

```bash
python3 -m pip install -e .
```

Then use the `peachtree` subcommands:

```bash
# Record a shell command with optional exit code and timing
peachtree track "docker ps -a | grep Up" --exit-code 0 --duration-ms 45

# Inspect recent commands (text or JSON)
peachtree recent --limit 10
peachtree recent --limit 10 --json

# Predict likely next commands for a prefix
peachtree predict git --limit 5

# Suggest reusable tools from frequent patterns
peachtree suggest --min-frequency 3 --json

# Preview a generated bash tool without writing files
peachtree generate "docker ps -a | grep Up" --frequency 5 --dry-run

# Write an executable bash tool and install_tools.sh installer
peachtree generate "docker ps -a | grep Up" --frequency 5 --output-dir ~/.peachtree/tools --installer
```

You can also run the interactive demo or individual modules directly:

```bash
bash demo.sh
python3 src/ai_engine/command_tracker.py
python3 src/tools/tool_generator.py
```

## 🧪 Running Tests & Lint

```bash
python3 -m pip install pytest ruff
python3 -m pip install -e .
ruff check src tests
pytest -v
```

## 📧 Contact

**Johnny Watters** (0ai-Cyberviser)
https://cyberviserai.com

---

*"Your computer that thinks ahead, codes for you, and protects itself."*

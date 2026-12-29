# 🌳 PeachTree OS

[![CI](https://github.com/GulfOfAmerica/PeachTree-standalone/actions/workflows/ci.yml/badge.svg)](https://github.com/GulfOfAmerica/PeachTree-standalone/actions/workflows/ci.yml)

**The World's First AI-Native Operating System**

An autonomous, self-evolving OS prototype that tracks command history, learns recurring shell workflows, and generates reusable shell tools.

## 📂 Project Structure

- `pyproject.toml` - Package metadata and `peachtree` console script entrypoint
- `src/peachtree_cli.py` - Unified `peachtree` CLI (`track`, `recent`, `predict`, `suggest`, `generate`, `stats`, `import`, `config`)
- `CHANGELOG.md` - Release notes and unreleased changes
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

Other commands:

```bash
# Show the CLI version (matches the v0.5.0 release)
peachtree --version

# Summary statistics for recorded commands
peachtree stats
peachtree stats --json

# Import commands from bash history (default ~/.bash_history)
peachtree import --history ~/.bash_history --limit 100
peachtree import --history ~/.bash_history --skip-duplicates

# generate refuses to overwrite an existing tool unless --force is given
peachtree generate "git status" --force

# Show the effective configuration and where each value comes from
peachtree config
```

### Configuration file

PeachTree reads an optional TOML config from `--config PATH`, then `$PEACHTREE_CONFIG`, then `~/.peachtree/config.toml`. Command-line flags override config values, and config values override the built-in defaults.

```toml
[peachtree]
db = "~/.peachtree/commands.db"
tools_dir = "~/.peachtree/tools"
recent_limit = 10
predict_limit = 5
suggest_min_frequency = 3
```

Unknown keys, wrong value types, invalid TOML, or a missing file given with `--config`/`$PEACHTREE_CONFIG` make the command exit with status 2 and an error message.

### Round 4 additions

- `peachtree import` reads zsh extended history (`: <start>:<elapsed>;<command>`) and drops a leading UTF-8 byte-order mark, so only the command itself is recorded.
- `peachtree import --skip-duplicates` avoids recording commands that are already in the database, which keeps repeated imports from inflating counts.
- Config files saved with a UTF-8 byte-order mark load normally, and a config file that is not valid UTF-8 exits 2 with an `Error:` message.

```bash
printf ': 1700000000:0;echo hi\n' > /tmp/zsh_history
peachtree import --history /tmp/zsh_history --skip-duplicates
# Imported 1 command(s) from /tmp/zsh_history
peachtree recent --limit 1
# 1. echo hi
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

# 🌳 PeachTree OS

[![CI](https://github.com/GulfOfAmerica/PeachTree-standalone/actions/workflows/ci.yml/badge.svg)](https://github.com/GulfOfAmerica/PeachTree-standalone/actions/workflows/ci.yml)

**The World's First AI-Native Operating System**

An autonomous, self-evolving OS prototype that tracks command history, learns recurring shell workflows, and generates reusable shell tools.

## 📂 Project Structure

- `src/ai_engine/command_tracker.py` - SQLite-backed command history tracker, pattern normalizer, and next-command predictor
- `src/tools/tool_generator.py` - Shell tool & installer generator from recurring command patterns
- `tests/` - Unit test suite covering tracking, SQLite LIKE escaping, bash history import, and generated-script validation
- `demo.sh` - Interactive end-to-end demo script
- `VISION.md` / `GETTING_STARTED.md` - Architecture vision and onboarding notes
- `docs/` - Launch and technical documentation

## 🚀 Quick Start

```bash
# Run the interactive demo
bash demo.sh

# Run individual modules directly
python3 src/ai_engine/command_tracker.py
python3 src/tools/tool_generator.py
```

## 🧪 Running Tests & Lint

```bash
python3 -m pip install pytest ruff
ruff check src tests
pytest -q
```

## 📧 Contact

**Johnny Watters** (0ai-Cyberviser)
https://cyberviserai.com

---

*"Your computer that thinks ahead, codes for you, and protects itself."*

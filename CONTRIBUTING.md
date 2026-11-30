# Contributing to MultiMac (Fork)

Thank you for your interest in contributing.

## Reporting Issues

1. Search existing issues before opening a new one.
2. Include: macOS version, Mac architecture (Intel/Apple Silicon), Python version, and the exact error message.
3. Attach the relevant section of `~/Desktop/MultiMac/Logs/multimac.log`.
4. Do **not** include personal information, serial numbers, or Apple credentials.

## Submitting Pull Requests

1. Fork this repository.
2. Create a branch: `git checkout -b fix/describe-the-fix`
3. Make your change with tests when possible.
4. Run the syntax check locally: `python -m py_compile $(find . -name "*.py" -not -path "./.venv/*")`
5. Open a PR with a clear description of the problem and the solution.

## Code Style

- Python 3.10+
- Type hints on all public functions
- No lines over 120 characters
- No `print()` in engine code — use `engine/logger.py`

## Testing Guidelines

- Hardware-required tests (actual USB writes) cannot be automated in CI.
- Non-destructive tests (catalog parsing, path resolution, URL validation) should be added to a `tests/` directory.
- Never commit Apple proprietary installer `.app`, `.dmg`, or `.pkg` files. The `.gitignore` blocks them, but double-check before pushing.

## What Not to Contribute

- Apple macOS installer files (any format)
- Non-Apple download URLs for macOS installers
- Changes that remove the original author credits
- Changes to the LICENSE file

## Original Project

This fork is based on [MultiMac by KantBStoppd](https://github.com/KantBStoppd/MultiMac). Please consider contributing general improvements upstream as well.

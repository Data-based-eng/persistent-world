# WorkersCompAI agent guide

## Project overview for agents

WorkersCompAI is a Python package for workers' compensation claim document processing. The package provides attestation narrative tooling, a summary evaluation framework, and shared scripts for optical character recognition, portable document format conversion, image transforms, summary prompting, and summarization with an OpenAI integration.

- Language: Python, `requires-python = ">=3.10"` in `pyproject.toml`.
- Packaging: setuptools, configured in `pyproject.toml`. The declared packages are `WorkersCompAI`, `WorkersCompAI.evals`, and `WorkersCompAI.scripts`.
- Primary package entry points: `WorkersCompAI/Attest_2_Narrative.py`, `WorkersCompAI/Attest_2_Narrative_Evaluator.py`, the modules under `WorkersCompAI/evals/`, and the modules under `WorkersCompAI/scripts/`.
- Graphical interface modules are stored under `gui/`. A static landing page is stored in `index.html`.

## Build, test, and verification commands

Install the package in editable mode:

```bash
python -m pip install -e .
```

Install the test extra and run the automated test suite:

```bash
python -m pip install -e ".[test]"
python -m pytest tests/
```

No linter is configured. No formatter is configured. No type checker is configured. No continuous integration workflow is configured.

## Repository structure

- `WorkersCompAI/`: the installable package, including the `evals/` evaluation framework and the `scripts/` shared scripts subpackage.
- `gui/`: graphical interface modules, organized by tab.
- `tests/`: the automated test suite (`test_scripts.py`, `test_summary_repair.py`).
- `data/`: data model code. The `data/` path is also listed in `.gitignore` for record files.
- `assets/`: image assets used by the landing page and the documentation.
- `archive/`, `versions/`: earlier application versions, retained as reference code and listed in `.gitignore`.
- `docs/`: project documentation, including the documentation ruleset.
- `pyproject.toml`: package metadata, dependencies, and optional dependency groups (`test`, `evals`, `gui`).
- `requirements.txt`: the full dependency list for the evaluation and graphical interface tooling.
- `index.html`: the static landing page.

## Code style and conventions

- Python modules in the package use snake_case file names, with the exception of the two attestation modules, which use PascalCase file names.
- Configuration is loaded from environment variables through `python-dotenv`; the summarizer requires the `OPENAI_API_KEY` environment variable.
- No automated code style enforcement is configured, so style consistency is maintained by matching the surrounding module.

## Boundaries and prohibitions

- Agents MUST comply with [the documentation rules](./docs/DOCUMENTATION_RULES.md).
- Agents MUST NOT commit secrets, credentials, or `.env` files. The `.env` path is listed in `.gitignore`.
- Agents MUST NOT commit identified medical records or claimant data. Record files under `data/` are listed in `.gitignore`.
- Agents MUST NOT add documentation that contains personal names, personal infrastructure references, informal status records, or collaboration history, as defined in [the documentation rules](./docs/DOCUMENTATION_RULES.md).
- Change history MUST be recorded only in [the changelog](./CHANGELOG.md).

## Authoritative documentation references

- [Documentation rules](./docs/DOCUMENTATION_RULES.md)
- [Repository readme](./README.md)
- [Changelog](./CHANGELOG.md)

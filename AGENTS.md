# persistent-world agent guide

## Project overview for agents

persistent-world is a single-file Python prototype for multi-frame fusion into a persistent voxel world. It tests four claims about comparing 360-degree construction walks over time: cross-visit marker repeatability, protection of thin walls during free-space carving, deletion of generated geometry by measured rays, and presence classification for occluded elements.

- Language: Python, `requires-python = ">=3.10"` in `pyproject.toml`.
- Packaging: setuptools, configured in `pyproject.toml`, with the build backend pinned to `setuptools==80.9.0` and `wheel==0.45.1`.
- Primary module: `exp_persistent_world.py`, which contains the `VoxelWorld` voxel grid with truncated signed distance function fusion, free-space carving and occupancy evidence, the box ray intersector, the 360-degree direction sampler, and the four experiment questions.
- There is no server, no network access, and no file input or output in the prototype.

## Build, test, and verification commands

Install the runtime dependencies:

```bash
python -m pip install -r requirements.txt
```

Install the development extra and run the automated test suite:

```bash
python -m pip install -e ".[dev]"
python -m pytest -v
```

Run the experiment:

```bash
python exp_persistent_world.py
```

No linter is configured. No formatter is configured. No type checker is configured. No continuous integration workflow is configured.

## Repository structure

- `exp_persistent_world.py`: the single-file experiment module.
- `test_exp_persistent_world.py`: the automated test suite for the experiment module.
- `README.md`: project overview, installation, usage, and headline results.
- `RESULTS.md`: verified prototype results.
- `run1.log`: recorded output of a verified experiment run.
- `docs/`: project documentation, including the documentation ruleset.
- `pyproject.toml`: package metadata, runtime dependencies, and the development extra.
- `requirements.txt`: the runtime dependency list (NumPy only; test tooling lives in the development extra).

## Code style and conventions

- Python code uses snake_case file and function names, matching the experiment module.
- Resource use is capped: voxel grid size, rays per call, sample direction count, ray range, and carving steps per ray all have explicit maximum values in `exp_persistent_world.py`.
- Non-finite inputs are filtered or rejected, and shape and configuration values are validated at construction.
- No automated code style enforcement is configured, so style consistency is maintained by matching the surrounding module.

## Boundaries and prohibitions

- Agents MUST comply with [the documentation rules](./docs/DOCUMENTATION_RULES.md).
- Agents MUST NOT commit secrets, credentials, or `.env` files. Secret patterns are listed in `.gitignore`.
- Agents MUST NOT add documentation that contains personal names, personal infrastructure references, informal status records, or collaboration history, as defined in [the documentation rules](./docs/DOCUMENTATION_RULES.md).
- Change history MUST be recorded only in [the changelog](./CHANGELOG.md).

## Authoritative documentation references

- [Documentation rules](./docs/DOCUMENTATION_RULES.md)
- [Repository readme](./README.md)
- [Changelog](./CHANGELOG.md)

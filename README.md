![persistent-world banner](assets/readme-banner.svg)

# persistent-world-prototype

A minimal, runnable voxel prototype for multi-frame fusion into a persistent world. The prototype tests four claims about comparing 360-degree construction walks over time: cross-visit marker repeatability, protection of thin walls during free-space carving, deletion of generated geometry by measured rays, and presence classification for occluded elements.

## Prerequisites

- Python 3.13 for the verified results recorded in `RESULTS.md`. The packaging metadata in `pyproject.toml` declares `>=3.10`.
- NumPy 2.5.5, pinned in `requirements.txt`. pytest 9.2.0 is a development dependency, in the `dev` extra in `pyproject.toml`.

## Installation

```bash
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
```

## Usage

Run the experiment:

```bash
./venv/bin/python exp_persistent_world.py
```

Run the test suite:

```bash
./venv/bin/pip install -e ".[dev]"
./venv/bin/python -m pytest -v
```

The experiment runs end to end in about 10 seconds. The recorded output of a verified run is in `run1.log`.

## Headline results

See [the verified prototype results](./RESULTS.md) for full measurements.

- Skeleton alignment model roughly halves marker error: 17.2 cm raw, 7.2 cm aligned (stated synthetic residual model, not a fitted alignment), level of detection about 14.3 cm. Inter-walk repeatability, Bessel-corrected over 500 trials, is 17.2 cm.
- Buffered and grazing-gated carving cut false contradiction of a real 15 cm partition from 31.8% (naive) to 0.0%, with removed-element negative evidence 84.8% compared with 91.9% naive.
- 82.5% of injected hallucinated voxels (1,170 of 1,418 actually injected; 1,560 geometric, 142 excluded as already measured) were carved by real rays.
- Presence classification: 10/10, with zero false absent errors on occluded elements, under surface-shell scoring.

## Documentation

- [Agent guidance](./AGENTS.md)
- [Changelog](./CHANGELOG.md)
- [Documentation rules](./docs/DOCUMENTATION_RULES.md)
- [Verified prototype results](./RESULTS.md)

## Contributing

Contributions MUST follow [the agent guidance](./AGENTS.md) and [the documentation rules](./docs/DOCUMENTATION_RULES.md).

## License

This project is licensed under the MIT + NO CLAUDE License (MITNC-1.0). See [the license](./LICENSE) for the full text.

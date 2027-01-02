<p align="center">
  <img src="assets/readme-banner.svg" alt="persistent-world — voxel prototype for multi-frame fusion" width="100%">
</p>

<h1 align="center">persistent-world</h1>

<p align="center"><em>Walk the site twice. Does the world hold still?</em></p>

<p align="center">
  <img alt="Python >=3.10" src="https://img.shields.io/badge/python-%3E%3D3.10-FF7A18?style=flat-square">
  <img alt="NumPy 2.5.5 pinned" src="https://img.shields.io/badge/numpy-2.5.5-FFB000?style=flat-square">
  <img alt="Version 0.1.1" src="https://img.shields.io/badge/version-0.1.1-6D350D?style=flat-square">
  <img alt="License MITNC-1.0" src="https://img.shields.io/badge/license-MITNC--1.0-100C07?style=flat-square">
</p>

A minimal, runnable voxel prototype for multi-frame fusion into a persistent world. It compares 360-degree construction walks taken on different days and asks whether the fused world can be trusted: do markers land in the same place, do thin walls survive free-space carving, do measured rays delete geometry that was only generated, and can occluded elements be classified without calling them absent?

No screenshots, no demo reel — the evidence here is a synthetic scene, a pinned test suite, and numbers you can reproduce in about ten seconds.

## Four questions, measured

- **Q1 — Marker repeatability.** Across visits, do the same markers come back to the same coordinates, and how far does a skeleton alignment model move the error?
- **Q2 — Thin walls under carving.** When day 2 arrives shifted, does free-space carving falsely contradict a real 15 cm partition — and do buffering and grazing-gating stop it?
- **Q3 — Measured over generated.** If hallucinated voxels are injected into the world, how many does a later walk's real rays carve back out?
- **Q4 — Presence in the dark.** For elements nobody can see on day 3, does the classifier say "unobserved" instead of guessing "absent"?

The scene behind all four: a 12 m × 8 m × 3 m floor plate with a corridor, a side room, and a closed mechanical closet; 10 camera stations, 5,400 rays per station. Full setup and measurements live in [the verified prototype results](./RESULTS.md).

## Run the walk

Prerequisites: Python 3.13 for the verified results recorded in `RESULTS.md` (the packaging metadata in `pyproject.toml` declares `>=3.10`), and NumPy 2.5.5, pinned in `requirements.txt`. pytest 9.2.0 is a development dependency, in the `dev` extra in `pyproject.toml`.

```bash
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/python exp_persistent_world.py
```

The experiment runs end to end in about 10 seconds. The recorded output of a verified run is in `run1.log`.

Run the test suite:

```bash
./venv/bin/pip install -e ".[dev]"
./venv/bin/python -m pytest -v
```

## What the numbers actually say

See [the verified prototype results](./RESULTS.md) for full measurements.

- Skeleton alignment model roughly halves marker error: 17.2 cm raw, 7.2 cm aligned (stated synthetic residual model, not a fitted alignment), level of detection about 14.3 cm. Inter-walk repeatability, Bessel-corrected over 500 trials, is 17.2 cm.
- Buffered and grazing-gated carving cut false contradiction of a real 15 cm partition from 31.8% (naive) to 0.0%, with removed-element negative evidence 84.8% compared with 91.9% naive.
- 82.5% of injected hallucinated voxels (1,170 of 1,418 actually injected; 1,560 geometric, 142 excluded as already measured) were carved by real rays.
- Presence classification: 10/10, with zero false absent errors on occluded elements, under surface-shell scoring.

## Where the prototype is honest about its edges

This is a prototype (version 0.1.1), and `RESULTS.md` states its limits plainly:

- Q2, Q3, and Q4 each run on a single fixed seed; only Q1 averages over many Monte Carlo trials (500). Single-seed results are one measured realization, not a distribution.
- The marker noise and alignment residual are stated models, not fitted to data — the code samples the assumed residual directly and never fits an alignment.
- Grazing gating uses ground-truth box normals from the simulator (oracle normals). A real 360 depth system must estimate normals from noisy depth; that estimation is not modeled here.
- Hits within 0.25 m of the camera are discarded entirely, and free-space carving point-samples each ray at 0.8 voxel steps, so a ray clipping a voxel corner with a shorter chord can skip that voxel.

## Field notes & paperwork

- [Verified prototype results](./RESULTS.md)
- [Changelog](./CHANGELOG.md)
- [Agent guidance](./AGENTS.md)
- [Documentation rules](./docs/DOCUMENTATION_RULES.md)

## Contributing

Contributions MUST follow [the agent guidance](./AGENTS.md) and [the documentation rules](./docs/DOCUMENTATION_RULES.md).

## Physics settle bake (Physika)

`physics_settle.py` checks that box-shaped world elements are physically
plausible: each element gets a material preset (concrete, wood, brick,
steel) from the shared `physika-adapter` package, is dropped a short
distance onto a floor, and is baked with the Physika engine through headless
Blender. The report in `settle_result.json` measures, per element, sideways
displacement, drop, and height error against its resting height, and counts
how many elements settle stably where the fused world placed them.

Install the extra (Python 3.10 to 3.13; a Blender profile with the Physika
extension installed is also required for the bake), then run:

```bash
./venv/bin/pip install -e ".[physics]"
./venv/bin/python physics_settle.py -o physics-out --frames 48
```

Test (skips cleanly when the physics extra is not installed):

```bash
./venv/bin/python -m pytest test_physics_settle.py -v
```

Licence: the Physika engine and Python package are MIT or Apache-2.0 at
your option, the Physika Blender add-on is GPL-3.0-or-later, and
`physika-adapter` is MIT or Apache-2.0 at your option. This project remains
under the licence below.

## License

This project is licensed under the MIT + NO CLAUDE License (MITNC-1.0). See [the license](./LICENSE) for the full text.

---

<p align="center"><sub>persistent-world-prototype · a coresapian inc. experiment in worlds that remember</sub></p>

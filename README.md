# persistent-world-prototype

A minimal, runnable voxel prototype for multi-frame fusion into a persistent
world, built to test four claims from a research brief on comparing 360-degree
construction walks over time:

1. Cross-visit marker repeatability, raw floorplan-anchored vs skeleton-aligned.
2. Whether uncertainty-buffered, grazing-gated free-space carving protects real
   thin walls from false deletion under a 20 cm registration shift.
3. Whether real measured rays delete generated (hallucinated) geometry without
   measured geometry being contaminated in return.
4. Whether element presence can be classified without ever reporting an
   occluded element as absent.

## Run it

```
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/python exp_persistent_world.py
./venv/bin/python -m pytest -v
```

Requires Python 3.13 (the version the verified results were produced
on; dependencies are pinned in requirements.txt). Runs end to end in
about 10 seconds on a MacBook Pro. `run1.log` is the recorded output
of the verified regenerated run (2026-12-01, after the code-review
fixes and the full code audit fixes, Python 3.13, NumPy 2.5.5).

## Headline results (measured, regenerated after review and audit fixes; see RESULTS.md)

- Skeleton alignment model roughly halves marker error: 17.2 cm raw,
  7.2 cm aligned (stated synthetic residual model, not a fitted alignment),
  level of detection about 14.3 cm. Inter-walk repeatability, Bessel-corrected
  over 500 trials, is 17.2 cm.
- Buffered + grazing-gated carving cut false contradiction of a real 15 cm
  partition from 31.8% (naive) to 0.0%, with removed-element negative
  evidence 84.8% vs 91.9% naive.
- 82.5% of injected hallucinated voxels (1,170 of 1,418 actually injected;
  1,560 geometric, 142 excluded as already measured) were carved by real
  rays; the remaining fringe motivates primitive-level pruning.
- Presence classification: 10/10, with zero false "absent" errors on occluded
  elements, under surface-shell scoring.

## Documentation

- [Agent guidance](./AGENTS.md)
- [Changelog](./CHANGELOG.md)
- [Documentation rules](./docs/DOCUMENTATION_RULES.md)
- [Verified prototype results](./RESULTS.md)

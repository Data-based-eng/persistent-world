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
./venv/bin/pip install numpy
./venv/bin/python exp_persistent_world.py
```

Runs end to end in under a minute. `run1.log` is the recorded output of the
verified run (2026-11-30, Python 3.13, NumPy 2.5.5).

## Headline results (measured, see RESULTS.md for full detail)

- Skeleton alignment roughly halves marker error: 16.0 cm raw, 7.2 cm aligned,
  level of detection about 14.4 cm.
- Buffered + grazing-gated carving cut false contradiction of a real 15 cm
  partition from 3.5% to 0.0%, at the cost of weaker carving of genuinely
  removed elements (32.0% vs 42.2% negative evidence).
- 43.2% of injected hallucinated voxels were carved by real rays; the
  remaining fringe motivates primitive-level pruning.
- Presence classification: 9/10, with zero false "absent" errors on occluded
  elements. The one failure (a thick column) produced the surface-shell
  scoring rule in RESULTS.md.

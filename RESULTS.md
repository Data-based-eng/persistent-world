# Verified prototype results

Executed 2026-11-30 on a MacBook Pro (Python 3.13, NumPy 2.5.5).
Numbers regenerated 2026-11-30 after fixing all 12 code-review findings
(branch fix-review-findings). Several fixes change measured results by
design: the Q1 repeatability RMSE (Bessel correction plus 500 Monte Carlo
trials), Q3 voxel counts (the +1 bleed exactly explained the reported
1,701 vs the correct 1,560 geometric voxels), wall support percentages
(denser uniform-solid-angle sampling, 5,400 rays per station instead of
900), and element ratios (surface-shell scoring). Earlier numbers are
superseded; the before/after table is in the regeneration note at the end.
Scene: 12 m x 8 m x 3 m floor plate, corridor + side room + closed mechanical
closet, 10 camera stations, 5,400 rays per station. Day 2 carries a 20 cm cross
visit shift and depth noise growing as 1/cos(incidence), capped at 20 cm.
Marker noise model (stated, not fitted): 10 cm/axis per observation,
7 cm/axis per walk bias, 5 cm/axis skeleton alignment residual.
Full output: run1.log (the regenerated run).
Limitation: Q2, Q3 and Q4 each run on a single fixed seed (seed values in
the code). Only Q1 averages over many Monte Carlo trials (500). Single-seed
results should be read as one measured realisation, not a distribution.
Known prototype simplification: grazing gating uses ground-truth box
normals from the simulator (oracle normals). A real 360 depth system must
estimate normals from noisy depth; that estimation is not modelled here.

## Q1: marker repeatability (6 markers, 3 walks, 500 trials)

- Raw floorplan-anchored RMSE: 17.2 cm
- Inter-walk repeatability (Bessel-corrected, ddof=1): 17.2 cm
- Skeleton-aligned RMSE: 7.2 cm, level of detection floor about 14.3 cm.
  This number is a stated synthetic post-alignment residual model
  (5 cm/axis), not a fitted alignment: the code samples the assumed
  residual directly and never fits an alignment to data.

## Q2: carving under a 20 cm shift (15 cm partition)

- Naive carving: real partition falsely contradicted 49.4% of observed
  shell voxels; new wall support 36.9%; removed hoarding negative
  evidence 91.9%.
- Buffered (per-ray margin from pose and range noise combined in
  quadrature, plus half a voxel) + grazing-gated (over 65 degrees)
  carving: false contradiction 0.0%; new wall support 48.8%; removed
  hoarding negative evidence 84.8%.
- Rotational case (new): day 2 with an additional 1.5 degree yaw error,
  buffered + grazing-gated: false contradiction 0.0%; new wall support
  18.0%; removed hoarding negative evidence 82.6%. A constant margin
  does not cover rotational displacement (about 26 cm at 10 m for
  1.5 degrees); support for the new wall drops sharply even though the
  real partition is still protected in this scene.
- The buffer protects real walls completely in this scene under both
  translation and the tested rotation, but the naive contradiction rate
  is far worse than the pre-fix volume scoring suggested (49.4%, not
  3.5%). Thin-wall confirmation improved with denser sampling under
  both settings.

## Q3: measured over generated

- 1,560 geometric voxels in the hallucinated wall box
  (20 x 3 x 26 at 0.10 m); 1,418 actually injected on day 1, because
  142 voxels already held measured evidence (140 with positive hits at
  or above threshold, plus weight-only voxels) and were excluded at
  injection time (Lesson 1).
- Day 2 real rays carved 1,170 (82.5%), logged as correction events;
  248 fringe voxels remained, motivating primitive-level pruning once a
  majority of a generated primitive is pierced.
- 7 new measured positive hits sit inside the hallucinated volume,
  counted excluding pre-existing day-1 measurements. The 140
  pre-existing day-1 positive voxels inside the volume are reported
  separately and are not counted as contamination.

## Q4: day 3 presence (10 BIM elements)

- 10/10 correct. Both occluded closet elements reported unobserved;
  zero false absent errors.
- column_1 (40 cm thick), previously classified absent, is now
  classified present under surface-shell scoring.

## The two failure lessons

1. Never inject generated geometry into voxels already holding measured
   evidence. Store separation is not enough; injection-time exclusion is
   required, and pre-injection measurements must be excluded when
   auditing a generated volume for contamination. Implemented in
   add_generated_box and in the Q3 audit.
2. Presence is a surface property, not a volume property. Score element
   presence over the element's surface shell voxels, normalised over
   observed shell voxels only. Corrected diagnosis: column_1 did not
   fail because unobservable interior voxels were counted as negative
   evidence (the old observation mask already excluded voxels with no
   positive and no negative evidence). It failed because (a) the +1
   voxel bleed in the old indexing scored a 10 cm layer of open air
   around the element, and that air accumulated carving (negative)
   evidence, and (b) noise-overshoot rays carved the outer shell and
   interior when scoring was not restricted to the surface shell.
   Implemented as surface-shell scoring in elem_metrics, with
   observation counts using the same thresholds as the ratios
   (positive at or above 1.0, negative at or above 2.0).

## Regeneration note: before / after the review fixes

| Measure | Before | After |
|---|---|---|
| Q1 raw RMSE | 16.0 cm | 17.2 cm |
| Q1 repeatability RMSE | 13.8 cm | 17.2 cm |
| Q1 skeleton RMSE / LoD | 7.2 cm / 14.4 cm | 7.2 cm / 14.3 cm |
| Q2 naive partition contradicted | 3.5% | 49.4% |
| Q2 naive new wall support | 14.1% | 36.9% |
| Q2 naive hoarding negative | 42.2% | 91.9% |
| Q2 buffered partition contradicted | 0.0% | 0.0% |
| Q2 buffered new wall support | 23.1% | 48.8% |
| Q2 buffered hoarding negative | 32.0% | 84.8% |
| Q3 injected | 1,701 | 1,418 (of 1,560 geometric) |
| Q3 carved | 734 (43.2%) | 1,170 (82.5%) |
| Q3 remaining | 967 | 248 |
| Q3 positive hits inside | 47 (including pre-existing) | 7 new (140 pre-existing excluded) |
| Q4 score | 9/10 (column_1 wrong) | 10/10 |

Conclusions that changed: Q1 repeatability is no longer lower than the
raw error (independent per-walk bias makes the two about equal; the old
13.8 cm was the Bessel bias); the naive carving danger was understated
(49.4%, not 3.5%); Q3 carving is much stronger with denser sampling
(82.5%, not 43.2%); Q4 now passes fully.
Conclusions that survived: skeleton residual model still roughly halves
marker error; buffered + grazing-gated carving still protects the real
partition completely (0.0%) under translation and the tested rotation;
real rays still delete generated geometry without the generated layer
deleting measured geometry; occluded elements are still never reported
absent.

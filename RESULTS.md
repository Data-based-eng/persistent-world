# Verified prototype results

Verified results were produced with Python 3.13 and NumPy 2.5.5. Full output is recorded in `run1.log`. The end-to-end regression test in `test_exp_persistent_world.py` pins every headline result in this document.

Scene: 12 m x 8 m x 3 m floor plate, corridor and side room and closed mechanical closet, 10 camera stations, 5,400 rays per station. Day 2 carries a 20 cm cross-visit shift and depth noise growing as 1/cos(incidence), capped at 20 cm.

Marker noise model (stated, not fitted): 10 cm per axis per observation, 7 cm per axis per walk bias, 5 cm per axis skeleton alignment residual.

Limitation: Q2, Q3, and Q4 each run on a single fixed seed (seed values in the code). Only Q1 averages over many Monte Carlo trials (500). Single-seed results represent one measured realization, not a distribution.

Known prototype limitations: hits within 0.25 m of the camera are discarded entirely, endpoint included; and free-space carving point-samples each ray at 0.8 voxel steps, so a ray clipping a voxel corner with a shorter chord can skip that voxel.

Known prototype simplification: grazing gating uses ground-truth box normals from the simulator (oracle normals). A real 360 depth system must estimate normals from noisy depth; that estimation is not modeled here.

## Q1: marker repeatability (6 markers, 3 walks, 500 trials)

- Raw floorplan-anchored RMSE: 17.2 cm
- Inter-walk repeatability (Bessel-corrected, ddof=1): 17.2 cm
- Skeleton-aligned RMSE: 7.2 cm, level of detection floor about 14.3 cm. This number is a stated synthetic post-alignment residual model (5 cm per axis), not a fitted alignment: the code samples the assumed residual directly and never fits an alignment to data.

## Q2: carving under a 20 cm shift (15 cm partition)

- Naive carving: real partition falsely contradicted 31.8% of observed shell voxels; new wall support 36.9%; removed hoarding negative evidence 91.9%.
- Buffered (per-ray margin from pose and range noise combined in quadrature, plus half a voxel) and grazing-gated (over 65 degrees) carving: false contradiction 0.0%; new wall support 48.8%; removed hoarding negative evidence 84.8%.
- Rotational case: day 2 with an additional 1.5 degree yaw error, buffered and grazing-gated: false contradiction 0.0%; new wall support 18.0%; removed hoarding negative evidence 82.6%. A constant margin does not cover rotational displacement (about 26 cm at 10 m for 1.5 degrees); support for the new wall drops sharply even though the real partition is still protected in this scene.
- The buffer protects real walls completely in this scene under both translation and the tested rotation. Thin-wall confirmation uses denser sampling under both settings.

## Q3: measured over generated

- 1,560 geometric voxels in the hallucinated wall box (20 x 3 x 26 at 0.10 m); 1,418 actually injected on day 1, because 142 voxels already held measured evidence and were excluded at injection time. The excluded composition is printed in the run log: 140 with positive hits at or above the 1.0 threshold, 2 sub-threshold positive voxels (0 < occ_pos < 1.0, grazing-only hits), and 0 weight-only voxels. The endpoint update always writes occ_pos and weight together, so a weight-only voxel cannot arise in this pipeline.
- Day 2 real rays carved 1,170 (82.5%), counted as generated voxels cleared (the correction-events counter counts unique voxels cleared, not individual rays); 248 fringe voxels remained, motivating primitive-level pruning once a majority of a generated primitive is pierced.
- 7 new measured positive hits sit inside the hallucinated volume, counted excluding pre-existing day-1 measurements. The 140 pre-existing day-1 positive voxels inside the volume are reported separately and are not counted as contamination.

## Q4: day 3 presence (10 BIM elements)

- 10/10 correct. Both occluded closet elements reported unobserved; zero false absent errors.
- column_1 (40 cm thick) is classified present under surface-shell scoring.

## Failure lessons

1. Generated geometry MUST NOT be injected into voxels already holding measured evidence. Store separation is not enough; injection-time exclusion is required, and pre-injection measurements must be excluded when auditing a generated volume for contamination. Implemented in `add_generated_box` and in the Q3 audit.
2. Presence is a surface property, not a volume property. Element presence is scored over the element surface shell voxels, normalized over observed shell voxels only. Surface-shell scoring in `elem_metrics` uses observation counts with the same thresholds as the ratios (positive at or above 1.0, negative at or above 2.0).

For documentation guidance, see [the repository readme](./README.md).

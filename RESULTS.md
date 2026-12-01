# Verified prototype results

Executed 2026-11-30 on a MacBook Pro (Python 3.13, NumPy 2.5.5).
Scene: 12 m x 8 m x 3 m floor plate, corridor + side room + closed mechanical
closet, 10 camera stations, 900 rays per station. Day 2 carries a 20 cm cross
visit shift and depth noise growing as 1/cos(incidence), capped at 20 cm.
Marker noise model (stated, not fitted): 10 cm/axis per observation,
7 cm/axis per walk bias, 5 cm/axis skeleton alignment residual.
Full output: run1.log.

## Q1: marker repeatability (6 markers, 3 walks)

- Raw floorplan-anchored RMSE: 16.0 cm
- Inter-walk repeatability: 13.8 cm
- Skeleton-aligned RMSE: 7.2 cm, level of detection floor about 14.4 cm

## Q2: carving under a 20 cm shift (15 cm partition)

- Naive carving: real partition falsely contradicted 3.5% of observed voxels;
  new wall support 14.1%; removed hoarding negative evidence 42.2%.
- Buffered (2 sigma endpoint margin) + grazing-gated (over 65 degrees)
  carving: false contradiction 0.0%; new wall support 23.1%; removed
  hoarding negative evidence 32.0%.
- The buffer protects real walls completely in this scene, but weakens
  carving of genuinely removed elements, and thin-wall confirmation stays
  weak under both settings because noisy endpoints scatter into
  neighbouring voxels.

## Q3: measured over generated

- 1,701 generated voxels injected as a hallucinated wall on day 1.
- Day 2 real rays carved 734 (43.2%), logged as correction events;
  967 fringe voxels remained, motivating primitive-level pruning once a
  majority of a generated primitive is pierced.
- 47 measured positive hits sit inside the hallucinated volume: the
  injected box overlaps the face of a real day 1 hoarding panel, so
  genuine pre-injection measurements occupy the same voxels.

## Q4: day 3 presence (10 BIM elements)

- 9/10 correct. Both occluded closet elements reported unobserved;
  zero false absent errors.
- Failure: column_1 (40 cm thick) classified absent while present,
  because volume scoring counts its unobservable interior voxels as
  negative evidence.

## The two failure lessons

1. Never inject generated geometry into voxels already holding measured
   evidence. Store separation is not enough; injection-time exclusion is
   required, and pre-injection measurements must be excluded when
   auditing a generated volume for contamination.
2. Presence is a surface property, not a volume property. Score element
   presence over the element's surface shell voxels, normalised over
   observed shell voxels only. Volume scoring misjudges thick elements
   no matter how it is normalised.

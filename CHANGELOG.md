# Changelog

All notable changes to this project are documented in this file.

The format is based on Keep a Changelog, and this project adheres to Semantic Versioning.

## [Unreleased]

### Fixed

- Fixed the pin parser in the waiver test truncating epoch versions, missing the arbitrary-equality `===` operator and spaced extras spellings, and matching pins inside comments; the waiver tie is now checked in both directions (the pins named in the waiver must be exactly the pins present in the pin files).
- Fixed the remaining audit L2 priors in `integrate_rays` and `VoxelWorld`: non-numeric and boolean scalars raise ValueError, boolean/infinite/complex grid dimensions raise ValueError, complex inputs raise ValueError instead of warning and discarding the imaginary part, and hit normals must be unit length. Added the missing `integrate_rays` docstring.
- Fixed `hit_pts=None` skipping `depth_sigmas` validation, fixed the ray-vector subtraction overflowing with a warning on extreme finite hits, and fixed the integrate status staying at `started` on BaseException paths such as KeyboardInterrupt: it now records `error` there too.

### Fixed

- Fixed `last_integrate_status` on raising paths: it now records `error` when a call raises, instead of staying at `started`, and `completed` is recorded only at the actual end of a call, after the endpoint section has run.
- Fixed the empty and all-nonfinite skip paths skipping validation: camera position, `pose_sigma`, and `grazing_deg` are validated before any skip, and `depth_sigmas` is validated against the raw ray count before the all-nonfinite skip.
- Fixed an overflow warning from the distance norm on extreme finite hits; the norm now runs under errstate and the resulting infinite distance is excluded by the existing validity filter.
- Fixed the requirements hash waiver and its test: the waiver now states the PEP 621 reason the `pyproject.toml` pins cannot carry hashes, and the pin parser in the test handles spaced and extras spellings.

### Fixed

- Fixed the recorded carve state going stale: `integrate_rays` resets `last_carve_rows` and `last_carve_truncated` at entry, records the call outcome in `last_integrate_status` on every exit path (empty input, no finite rays, no valid rays, completed), and issues at most one carve truncation warning per call.
- Fixed scalar and generator inputs to the ray paths raising TypeError: they now raise a defined ValueError, and empty or all-nonfinite integration calls record their skip in `last_integrate_status` instead of returning silently.
- Fixed overflow warnings on extreme coordinates in `world_to_idx` and in the count helpers, and fixed a one-dimensional point input raising AxisError: it now raises ValueError for a wrong shape.
- Fixed the requirements hash waiver wording to describe pip's require-hashes checking precisely, and tied the waiver test to the pins actually present in `requirements.txt` and `pyproject.toml`.

### Added

- Added visible carve truncation: `integrate_rays` now records `last_carve_rows` and `last_carve_truncated` on the world and issues a warning when the aggregate carve budget truncates a call. Rays are processed in input order, so when the budget binds the result depends on ray order; this is stated in the code and the changelog.

### Fixed

- Fixed the `world_to_idx` sentinel to capture not-a-number coordinates only; positive and negative infinity keep the per-axis saturation behaviour.
- Fixed `depth_sigmas` so its length is checked on the raw input before array conversion.
- Fixed the requirements hash waiver to name every pin it covers, including the `pyproject.toml` project, development, and build-system pins.

### Added

- Added an aggregate carve row cap and a rays-by-boxes product cap, with all count caps in the ray paths checked on the raw input length before any array conversion.
- Added a requirements hash pinning waiver at `docs/REQUIREMENTS_HASH_WAIVER.md`.

### Fixed

- Fixed `world_to_idx` so a not-a-number coordinate maps to an out-of-bounds sentinel instead of in-bounds index 0.
- Fixed extreme arange ratios to raise ValueError, consistent with the other validation, instead of OverflowError.
- Fixed `box_bounds` at extreme coordinates by clipping in the float domain before any integer cast, so the behaviour is defined with no overflow warning.

### Added

- Added arithmetic count caps computed before allocation for truncated signed distance function offsets, the rays-by-offsets product, and per-ray carving steps, closing an allocation bypass in the round 1 caps.
- Added a box count cap, and finite and range validation for pose sigma, grazing angle, and depth sigmas.
- Added a build backend hash pinning waiver at `docs/BUILD_BACKEND_WAIVER.md`.

### Fixed

- Fixed `world_to_idx` so large coordinates saturate to the integer range instead of overflowing.

### Added

- Added resource caps for voxel grid size, rays per call, sample direction count, ray range, and carving steps per ray.
- Added validation of shape and configuration values, and a finite-input filter for ray integration and ray-box intersection.
- Added secret patterns to `.gitignore`.

### Changed

- Pinned the build backend in `pyproject.toml` and moved pytest from the runtime requirements to a development extra.
- Corrected the agent guide and this changelog to describe this repository, and corrected the license line in the readme.

### Fixed

- Fixed the readme license line, which incorrectly stated that no license file is present.

## [0.1.1] - 2026-12-08

### Added

- Added Python packaging configuration in `pyproject.toml`.
- Added a test suite for the experiment module, plus a packaging test extra.

### Changed

- Updated the package version to 0.1.1.

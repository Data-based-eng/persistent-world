# Changelog

All notable changes to this project are documented in this file.

The format is based on Keep a Changelog, and this project adheres to Semantic Versioning.

## [Unreleased]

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

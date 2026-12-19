# Changelog

All notable changes to this project are documented in this file.

The format is based on Keep a Changelog, and this project adheres to Semantic Versioning.

## [Unreleased]

## [0.1.1] - 2026-12-08

### Added

- Added Python packaging configuration in `pyproject.toml`.
- Added a test suite for the scripts subpackage and the summary-repair engine, plus a packaging test extra.

### Changed

- Updated the package version to 0.1.1.

### Fixed

- Fixed the summary-repair replacement logic so corrected values that start with a digit no longer raise an error, and restored the general-replacement fallback test alongside the numeric-path regression test.

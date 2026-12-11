# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-11

First public release.

### Added

- sushi plugin that previews STL, STEP/STP, 3MF, IGES, OBJ, glTF/GLB and PLY
  files with f3d.
- Interactive turntable view: rotate, pan, zoom, pinch and double-click to
  reset, with fast frames while moving and a full-quality frame when idle.
- Rendering in the GNOME accent color, updated live when the accent changes.
- Details card with model statistics, file information, 3MF slicer settings
  (Bambu Studio, OrcaSlicer, PrusaSlicer) and STEP header data.
- Still-image fallback when the f3d Python bindings are unavailable.
- `sashimi-accent-sync` user service that keeps f3d thumbnails in the accent
  color and refreshes them in open GNOME Files windows.
- Install and uninstall scripts, tests, CI and documentation site.

[Unreleased]: https://github.com/ffalcinelli/sashimi/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/ffalcinelli/sashimi/releases/tag/v0.1.0

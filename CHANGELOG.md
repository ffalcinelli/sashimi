# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). sashimi is still
in its 0.0.x phase: any release may change or break things, so read the
entries before updating.

## [Unreleased]

## [0.0.3] - 2027-01-01

### Added

- A close button on the details card, which hides the card and leaves the
  preview open.

## [0.0.2] - 2026-12-22

### Added

- Keyboard control: <kbd>Shift</kbd>+arrows rotate, <kbd>+</kbd> and
  <kbd>-</kbd> zoom, <kbd>0</kbd> resets the view, <kbd>I</kbd> shows or
  hides the details.
- Screen readers get the file name and dimensions of the previewed model.
- Previews for OFF, BREP, XBF, FreeCAD, 3DS, FBX, COLLADA, Draco, VRML and
  USD files, with thumbnails in the accent color.
- A toolbar button to show the colors stored in the file instead of the
  accent color, for formats that have them.

### Changed

- Dragging stays smooth in large previews: frames get smaller while you move
  if the full size is too slow. The final frame is as sharp as before.
- Large 3MF files open faster and use much less memory.
- Dimensions of models smaller than 10 units have three decimals.

### Fixed

- The preview no longer freezes if the render helper dies. It starts again,
  or falls back to a still image.
- Files without a local path fail with a clear message.
- The installer no longer warns at random that sushi lacks the plugin API.
- glTF dimensions are shown in meters, not millimeters, and OBJ and PLY units
  are marked as assumed.
- No nonsense dimensions for empty scenes.

## [0.0.1] - 2026-12-11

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
- One-line installer (`curl … | bash`) that downloads the latest release,
  verifies its checksum and copies it into `~/.local`; it also updates
  (`--version` to pick one) and uninstalls (`--uninstall`). `--link` keeps
  the symlinked install for development.
- `make install` with `PREFIX`/`DESTDIR` for system-wide packages, and an
  Arch Linux PKGBUILD in `packaging/arch/`.
- Release workflow: a `vX.Y.Z` tag publishes the release tarball and its
  checksum.
- Tests, CI and documentation site.

[Unreleased]: https://github.com/ffalcinelli/sashimi/compare/v0.0.3...HEAD
[0.0.3]: https://github.com/ffalcinelli/sashimi/compare/v0.0.2...v0.0.3
[0.0.2]: https://github.com/ffalcinelli/sashimi/compare/v0.0.1...v0.0.2
[0.0.1]: https://github.com/ffalcinelli/sashimi/releases/tag/v0.0.1

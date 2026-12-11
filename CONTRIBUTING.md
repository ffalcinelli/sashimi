# Contributing to sashimi

Thanks for helping! Bug reports, ideas, documentation fixes and code are all
welcome.

This project follows the [GNOME Code of Conduct](https://conduct.gnome.org/).
Please be kind and assume good intentions.

## Reporting bugs

[Open an issue](https://github.com/ffalcinelli/sashimi/issues/new/choose) and
include:

- your distribution, and the versions of sushi and f3d
  (`f3d --version`; for sushi, your package manager);
- what you did and what you expected;
- the journal lines from the moment it failed:
  `journalctl --user --since "5 min ago" | grep -i -e sashimi -e NautilusPreviewer`.

If a specific file misbehaves and you can share it, attach it, or a smaller
file that shows the same problem.

## Changing the code

1. Fork the repository and create a branch.
2. Install from your clone with `./install.sh --link`. The plugin is
   symlinked, so your edits are live once sushi restarts:
   `pkill -f 'gjs -m .*org[.]gnome[.]NautilusPreviewer'`.
3. Run the tests and linters (see
   [Development](docs/development.md)):

   ```sh
   tools/run-tests.sh
   uvx ruff check .
   npm ci && npx eslint .
   shellcheck *.sh tools/*.sh
   ```

4. Open a pull request describing the change and how you tested it. Add a
   line to `CHANGELOG.md` under *Unreleased* for anything users will notice.

### Style

- **JavaScript (GJS):** ES modules, 4-space indentation, single quotes,
  `GObject.registerClass` for widgets, private `#fields` for internal state.
  Follow GNOME's [JavaScript style](https://gjs.guide/guides/gjs/style-guide.html).
- **Python:** standard library only in `render.py` (apart from f3d) and in the
  thumbnail service, so they run on any distribution without extra packages.
- **User-facing text:** sentence case, plain words, as in the
  [GNOME Human Interface Guidelines](https://developer.gnome.org/hig/).
- Every source file starts with an SPDX license header.

## License

By contributing, you agree that your contributions are licensed under the
GPL-3.0-or-later, like the rest of the project.

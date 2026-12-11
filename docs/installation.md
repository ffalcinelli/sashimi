# Installation

## Requirements

| Component | Version | Why |
| --- | --- | --- |
| GNOME Files with **sushi** | 51 or newer | sushi 51 is the first release with a plugin API |
| **f3d** | 4.x, with the Python bindings | renders the models; the bindings make the preview interactive |
| **Python** | 3.11 or newer | runs the render helper and the thumbnail service |
| systemd user session | any | only for the accent-colored thumbnails |

Without the f3d Python bindings, sashimi still works, but it shows a still
image rendered with the `f3d` command instead of the interactive view.

### Arch Linux

```sh
sudo pacman -S sushi f3d
```

The `f3d` package includes the Python bindings and the thumbnailers. This is
the setup the project is developed and tested on, in CI as well.

### Other distributions

Look for these packages:

- sushi (sometimes named `gnome-sushi`), version 51 or newer
- f3d, with its Python module. Check that it is there with:

  ```sh
  python3 -c 'import f3d; print(f3d.Engine.get_lib_info().version)'
  ```

  If you see "cannot allocate memory in static TLS block", that's fine:
  sashimi works around it automatically, see
  [Troubleshooting](troubleshooting.md#f3d-fails-to-import-with-a-tls-error).

If your distribution ships an older sushi, sashimi can't load: the plugin API
doesn't exist there.

## Install

### In your home directory (any distribution)

```sh
curl -fsSL https://raw.githubusercontent.com/ffalcinelli/sashimi/main/install.sh | bash
```

The installer downloads the latest
[release](https://github.com/ffalcinelli/sashimi/releases), checks it
against its published SHA-256 checksum, and copies it into your home
directory. It needs no root access. It checks the requirements first and
tells you what is missing. Run the same command again to update: it says
which version you had and which one you have now.

To read the script before running it:

```sh
curl -fsSLO https://raw.githubusercontent.com/ffalcinelli/sashimi/main/install.sh
less install.sh
bash install.sh
```

Options go after `bash -s --` when piping, or after the script name:

| Option | Effect |
| --- | --- |
| `--no-thumbnails` | install only the previewer; your thumbnails stay as f3d draws them |
| `--version X.Y.Z` | install that release instead of the latest |
| `--uninstall` | remove everything sashimi installed (see [Uninstall](#uninstall)) |
| `--link` | from a clone only: symlink the files instead of copying them (for development) |

For example:

```sh
curl -fsSL https://raw.githubusercontent.com/ffalcinelli/sashimi/main/install.sh | bash -s -- --no-thumbnails
```

The installer changes only files in your home directory:

| Path | What |
| --- | --- |
| `~/.local/share/sushi/plugins-1/sashimi.js` and `sashimi/` | the sushi plugin |
| `~/.local/bin/sashimi-accent-sync` | the thumbnail color service |
| `~/.config/systemd/user/sashimi-accent-sync.service` | its user unit, enabled and started |
| `~/.local/share/thumbnailers/f3d-plugin-*.thumbnailer` | f3d thumbnailers with your accent color |

It also stops sushi if it is running, so the next preview loads the new
version.

### Arch Linux (AUR)

```sh
yay -S sashimi      # or any other AUR helper
```

The package installs sashimi system-wide, in `/usr/lib/sushi/plugins-1/`.
The accent-colored thumbnails are a per-user service. Turn them on as your
user:

```sh
systemctl --user enable --now sashimi-accent-sync.service
```

If you also installed sashimi in your home directory, the copy in your home
takes precedence.

### From a clone

```sh
git clone https://github.com/ffalcinelli/sashimi.git
cd sashimi
./install.sh
```

This installs the version in the clone, with the same options as above.
`./install.sh --link` links the files instead of copying them, so your edits
are live once sushi restarts, and `git pull` updates the install. Keep the
clone where it is in that case.

### For packagers

`make install` installs sashimi system-wide, under `PREFIX` (default
`/usr/local`) and `DESTDIR`:

```sh
make install PREFIX=/usr DESTDIR="$pkgdir"
```

| Variable | Default | What |
| --- | --- | --- |
| `SUSHI_PLUGINDIR` | `$(LIBDIR)/sushi/plugins-1` | the sushi plugin |
| `BINDIR` | `$(PREFIX)/bin` | `sashimi-accent-sync` |
| `SYSTEMD_USERUNITDIR` | `$(LIBDIR)/systemd/user` | the user unit, pointing at `BINDIR` |
| `DOCDIR` | `$(PREFIX)/share/doc/sashimi` | README, changelog, sample models |
| `LICENSEDIR` | `$(PREFIX)/share/licenses/sashimi` | the license |

`LIBDIR` defaults to `$(PREFIX)/lib`. `SUSHI_PLUGINDIR` must be the system
plugin directory your sushi was built with: sushi only looks in that one
directory, which is `/usr/lib/sushi/plugins-1` on Arch Linux. Don't enable the
user unit globally; leave it to each user, as it changes files in their
home.

Release tarballs are at
`https://github.com/ffalcinelli/sashimi/releases/download/vX.Y.Z/sashimi-X.Y.Z.tar.gz`,
with a `.sha256` file next to them. `make check` runs the tests.
[`packaging/arch/PKGBUILD`](https://github.com/ffalcinelli/sashimi/blob/main/packaging/arch/PKGBUILD)
is a complete example.

## Try it

There are three sample models in
[`docs/samples/`](https://github.com/ffalcinelli/sashimi/tree/main/docs/samples)
in the repository, and in `/usr/share/doc/sashimi/samples/` with the AUR
package:

| File | Shows |
| --- | --- |
| `sample-vase.stl` | a binary STL with a header text |
| `sample-vase.3mf` | a 3MF project with slicer settings (the **Print** section) |
| `sample-bracket.step` | a STEP AP214 part from build123d (the **CAD** section) |

Open their folder in Files, select a model and press <kbd>Space</kbd>.

## Uninstall

If you installed sashimi in your home directory:

```sh
curl -fsSL https://raw.githubusercontent.com/ffalcinelli/sashimi/main/install.sh | bash -s -- --uninstall
```

or `./uninstall.sh` from a clone. This removes the plugin, the service, the
cache in `~/.cache/sashimi`, and the thumbnailers that sashimi created.
Thumbnailer files that you wrote yourself are kept; sashimi only changed
their color options.

With the AUR package, first restore the thumbnails as your user, if you
turned them on, then remove the package:

```sh
systemctl --user disable --now sashimi-accent-sync.service
sashimi-accent-sync --remove
sudo pacman -R sashimi
```

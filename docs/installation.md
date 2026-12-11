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

```sh
git clone https://github.com/ffalcinelli/sashimi.git
cd sashimi
./install.sh
```

`install.sh` changes only files in your home directory, and needs no root
access:

| Path | What |
| --- | --- |
| `~/.local/share/sushi/plugins-1/sashimi.js` and `sashimi/` | the sushi plugin (symlinks into the clone) |
| `~/.local/bin/sashimi-accent-sync` | the thumbnail color service (symlink) |
| `~/.config/systemd/user/sashimi-accent-sync.service` | its user unit, enabled and started |
| `~/.local/share/thumbnailers/f3d-plugin-*.thumbnailer` | f3d thumbnailers with your accent color |

Because the plugin is linked from the clone, keep the clone where it is. To
update, run `git pull`: the next preview uses the new code once sushi
restarts (the installer restarts it for you; see
[Troubleshooting](troubleshooting.md#changes-dont-show-up) otherwise).

### Options

- `./install.sh --no-thumbnails` installs only the previewer. Your thumbnails
  stay as f3d draws them.

## Try it

The clone contains three sample models in `docs/samples/`:

| File | Shows |
| --- | --- |
| `sample-vase.stl` | a binary STL with a header text |
| `sample-vase.3mf` | a 3MF project with slicer settings (the **Print** section) |
| `sample-bracket.step` | a STEP AP214 part from build123d (the **CAD** section) |

Open the folder in Files, select a model and press <kbd>Space</kbd>.

## Uninstall

```sh
./uninstall.sh
```

This removes the plugin, the service, the cache in `~/.cache/sashimi`, and the
thumbnailers that sashimi created. Thumbnailer files that you wrote yourself
are kept; sashimi only changed their color options.

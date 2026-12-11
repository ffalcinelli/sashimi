# Troubleshooting

## Read the logs

sushi logs to the user journal. Follow it while you press <kbd>Space</kbd>:

```sh
journalctl --user -f | grep -i -e sashimi -e NautilusPreviewer
```

sashimi's messages start with `sashimi:`.

For more detail, including the render helper's own output, run the previewer
service in a terminal. Stop the running one first (see below), then:

```sh
SASHIMI_DEBUG=1 /usr/lib/org.gnome.NautilusPreviewer
```

and press <kbd>Space</kbd> in Files. Some distributions install it in
`/usr/libexec/` instead. Press <kbd>Ctrl</kbd>+<kbd>C</kbd> when you're done;
the next <kbd>Space</kbd> starts it normally again.

## Pressing Space shows only an icon

- Check that the plugin is installed:

  ```sh
  ls -l ~/.local/share/sushi/plugins-1/
  ```

  You should see `sashimi.js` and `sashimi`. If they are missing, or are
  broken links into a clone you moved, run the installer again. With a
  system-wide install, look in `/usr/lib/sushi/plugins-1/` instead.
- Check sushi's version. The plugin API arrived in sushi 51. With an older
  sushi, the plugin can't load.
- Check that f3d is installed: `f3d --version`. Without it, sashimi doesn't
  register any file type.

## Changes don't show up

sushi keeps running in the background after the first preview, with the
plugin already loaded. Restart it after updating sashimi:

```sh
pkill -f 'gjs -m .*org[.]gnome[.]NautilusPreviewer'
```

The next <kbd>Space</kbd> starts a fresh sushi. You can also open a file
from a terminal, with an absolute path:

```sh
sushi "$PWD/docs/samples/sample-vase.stl"
```

## The preview is a still image you can't rotate

The journal says `sashimi: interactive preview unavailable, showing a still image`:
the f3d Python bindings couldn't be loaded. Check with:

```sh
~/.local/share/sushi/plugins-1/sashimi/render.py --check   # or /usr/lib/sushi/plugins-1/… with a system-wide install
```

It prints the f3d version when the bindings work.

### f3d fails to import with a TLS error

`import f3d` can fail with "cannot allocate memory in static TLS block" when
f3d links jemalloc. sashimi handles this itself by restarting the helper with
jemalloc preloaded, so `render.py --check` still works. To use the bindings
in your own scripts, preload it too:

```sh
LD_PRELOAD=libjemalloc.so.2 python3 -c 'import f3d'
```

## The preview is black, empty or very slow

The helper renders with EGL, on the GPU. Check that OpenGL works in your
session, for example by running `f3d` on the same file. On machines without
GPU acceleration, rendering falls back to software (llvmpipe) and full-quality
frames can take a second or more.

## Thumbnails still in the old color

GNOME Files keeps the thumbnails it already showed in memory, and some may
come from before sashimi was installed. Restart Files once:

```sh
nautilus -q
```

If they still don't change, check the service:

```sh
systemctl --user status sashimi-accent-sync
journalctl --user -u sashimi-accent-sync
```

## Report a bug

Please [open an issue](https://github.com/ffalcinelli/sashimi/issues/new/choose)
with your distribution, the sushi and f3d versions, and the journal lines from
the moment the preview failed.

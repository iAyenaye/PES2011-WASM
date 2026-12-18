# PES 2011 → WebAssembly (research prototype)

**Status: not playable.** The included genuine Wasm runs a translated startup slice and stops at the first allocator import, `s3eMallocBase` (`0x4a00004c`). This is not a game build: there is no game loop, menu, rendering, audio, controls, saves, or browser host. `tests/browser-smoke.html` is a diagnostic only.

The Wasm module has zero imports. A minimal JavaScript host is allowed for a browser port, but none is implemented here. The JavaScript in the smoke page only loads and starts the prototype; it does not implement game logic.

The latest continuation and blockers are recorded in `PROGRESS.md` and `AIRPLAY-NEXT-STEPS.md`. This is a startup research prototype, not a playable port.

## Rebuild and verify

Use a matching, legally obtained PES 2011 `PES2011.s3e`; it is deliberately not included. With Python 3, Node.js, and dependencies installed:

```sh
python3 -m pip install -r constructor/requirements-test.txt
python3 constructor/build.py /path/to/PES2011.s3e
python3 constructor/constructor_check.py prototype/pes2011-startup.wasm /path/to/PES2011.s3e
python3 tests/differential.py /path/to/PES2011.s3e
node tests/smoke.mjs
node tests/heap.mjs
python3 tests/airplay_allocator_reference.py /path/to/PES2011.s3e /path/to/libpes2011.so
(cd prototype && sha256sum -c SHA256SUMS.txt)
```

The differential tests compare only translated startup checkpoints against the original ARM/Thumb reference running in Unicorn. The allocator probe records offline ARM observations; it is not a Wasm parity test. Unicorn is test-only, not in Wasm or a runtime emulator. The later constructor path up to the allocator import is an ARM-only reference trace, not translated Wasm.

For the HTML smoke page, serve the repository over HTTP (do not open it as `file://` because it fetches the Wasm):

```sh
python3 -m http.server 8000
# Open http://127.0.0.1:8000/tests/browser-smoke.html in Chromium.
```

It tests Wasm fetch, validation, instantiation, zero imports, and `start()` reaching `0x4a000050`; it does not test gameplay. See [PROGRESS.md](PROGRESS.md) and [AIRPLAY-NEXT-STEPS.md](AIRPLAY-NEXT-STEPS.md).

# PES 2011 WASM — original engine boot test

**Status: not playable.** This is a browser-host addition to `iAyenaye/PES2011-WASM` (`c11cee045b5f3dff03c3dc3f51a734b877e6cd86`). It complements, rather than replaces, the hand-lifted startup WAT in `prototype/`. To integrate it, copy `web/`, `start.py`, and `tests/boot.cjs` into the existing checkout without replacing the upstream `README.md`, `PROGRESS.md`, `prototype/`, or other tests. Keep this guide as `BOOT-TEST.md` in an integrated checkout. Nothing is pushed or deployed.

## Run locally

1. Extract this ZIP. Install Python 3 if needed. From the extracted folder run `python3 start.py` (Windows: `py start.py`). First launch downloads two pinned open-source runtime dependencies; later launches use the local copies.
2. Open <http://127.0.0.1:8000/> in a current browser. Select `PES2011.s3e` and `package.dz` from the `assets/` directory of your matching Android game data, and click **Run boot test**. No game files are built in, requested from the Internet, or sent to the server. `package.dz` is optional for a no-archive diagnostic.
3. Read or download the boot report. Do not open `index.html` by double-clicking: the worker and SHA-256 verification expect the local HTTP server.

If the main port is in use, run `python3 start.py --port 8001`. Offline setup is possible with `python3 start.py --cache PATH`, where `PATH` contains the npm dependency archives `unicorn-js-2.1.4.tgz` and `lzma-2.3.2.tgz`. Their URLs and hashes are pinned in `start.py`.

## Supported inputs

These are the original Android assets inspected at decompile revision `2e4d5c2851d799e3cf3e3c09ee7d8aae0bf85851`, under `PES2011_decoded/assets/`. Use files from your own copy.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `PES2011.s3e` | 812,632 | `fa565f26029eb91b61f86376bdcd6337835e0c4e8c849ab07ebb61a79823130e` |
| `package.dz` | 37,338,999 | `eb1b2e276e15e7fbbd1c6db0202c40322d134173918562199ba2bbb458c0447c` |

## What this runs

The worker decompresses and maps the original XE3U image at its expected address. Unicorn.js runs the ARM/Thumb/VFP instructions inside WebAssembly; JavaScript provides the host service handlers, not football gameplay. A bounded bootstrap allocator copies live bytes on reallocation. Read-only file handlers let the guest open the original `package.dz` and read its index. The guest filesystem registration descriptor is recorded; dispatch through the guest VFS callback table is not implemented. A 30-second watchdog can terminate the worker, and the host stops at the first unknown or unimplemented service instead of silently returning a dummy value.

The first constructor allocation requests `0xa00` bytes. The tested bootstrap reaches the image's `s3eSocketAccept` import at `0x4a000334`, from `0x4a0aaca1` and with arguments `0x0, 0x40, 0x40, 0x4a0aac97`. The caller appears to expect an allocated pointer, so do not implement it as a browser socket or bypass it by returning `-1`. Neither networking nor a graphics, audio, controller, saves, or match loop bridge is supplied.

### Regression check

```sh
python3 start.py --prepare-only
node tests/boot.cjs /path/to/PES2011.s3e /path/to/package.dz
```

The Node regression passed with both original files and rejected a same-size tampered S3E. Headless Chromium also exercised the file-picker/worker path with both originals, using a local file origin enabled by the test harness; it showed the same stop after 8,377 intercepted Airplay calls and 21,627 archive bytes read. The Chromium test did not validate the local HTTP server in this sandbox. For everyday use, run the loopback server in step 1, not a browser with file access flags. Upstream startup checks remain `node tests/smoke.mjs` and `node tests/heap.mjs` in the original repository.

### Runtime dependencies

- [Unicorn.js 2.1.4](https://github.com/AlexAltea/unicorn.js), ARM build; GPL-2.0. The bootstrap fetches the unmodified npm release. Refer to the upstream source repository and its Unicorn submodule for its source, notices and rebuild instructions.
- [LZMA-JS 2.3.2](https://github.com/LZMA-JS/LZMA-JS), MIT. The bootstrap fetches the unmodified npm release.

This archive contains neither dependency bundle nor the original game. It adds files only; no upstream files are replaced.

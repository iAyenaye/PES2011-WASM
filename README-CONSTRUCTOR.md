# PES 2011 → WebAssembly: constructor continuation

**Real WebAssembly. Not yet playable.** This overlay continues the actual upstream startup prototype at commit `2494a2bbbf3adc63599da2a0ff725cfd8fddf593`. Copy its contents onto a local checkout of that commit to replace the startup artifacts and append to the progress log; the overlay also works standalone. No changes have been pushed to GitHub.

The release module statically links Wasm basic blocks derived from the original `PES2011.s3e`. It does not execute, decode or interpret ARM instructions at runtime. It imports nothing and needs no JavaScript or CPU emulator. The included headless host uses Wasmtime. Unicorn is strictly an optional, separate reference test dependency. No APK, S3E executable, or game asset archive is included.

## Run

```sh
python3 -m pip install -r constructor/requirements.txt
python3 constructor/smoke.py
(cd prototype && sha256sum -c SHA256SUMS.txt)
```

`start()` → `0x4a000050` (register allocator callbacks), `resume()` → `0x4a1d28f0` (constructor entry), `run_constructor()` → `0x4a00004c` (`s3eMallocBase`). The pending call requests `0xa00` bytes. The export stops before the call; it does not return mock success or use the separate heap as a drop-in implementation. The new checkpoint preserves ARM registers, CPSR, FPSCR, and 32 VFP registers. In a custom host, starting from fresh memory, use the default aligned initial SP and CPSR `0x1d3`; only the standard startup path and finite default-mode VFP operations on that path are supported. Untranslated control-flow targets trap.

## Verify and rebuild

Use a local matching copy of `PES2011_decoded/assets/PES2011.s3e` from the linked decompile project. The build validates its SHA-256 and XE3U headers before use. `constructor_cfg.json` describes the verified static slice and its data offsets. `startup.upstream.wat` is the pinned baseline, so no prior generated files are needed.

```sh
python3 -m pip install -r constructor/requirements-test.txt
python3 constructor/build.py /path/to/PES2011.s3e
python3 constructor/constructor_check.py prototype/pes2011-startup.wasm /path/to/PES2011.s3e
```

**Verified:** 128/128 deterministic varied startup states at all three checkpoints, including complete stack contents, CPU registers, VFP registers at the new checkpoint, and mapped image writes; allocator operations no longer corrupt the saved callback slots. Two independent builds produced identical artifacts. Only the original ARM side of the comparative test uses Unicorn.

## What remains

1. Implement the real `s3eMallocBase` contract and its return path; check allocator callbacks, return register, and memory effects against the Airplay runtime. This slice establishes call arguments, not the contract or behavior of Airplay itself.
2. Translate the remaining startup and game code and implement the Airplay platform services for loading game data, graphics, audio, input, timing, and saves. The Android decompile supplies wrapper code and compiled binaries, not buildable engine source.
3. For ordinary browsers, a Wasm module does not start itself from HTML or have direct access to canvas, audio and input. A playable browser build needs host bindings (normally a minimal JavaScript bootstrap/bridge); that can leave all game execution in Wasm. For absolutely no JavaScript, this release is a headless native Wasm milestone, not a browser game.

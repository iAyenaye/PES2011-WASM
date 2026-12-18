# Progress log

## 2026-12-18: startup prototype
**Done**
- Translated the first 20 ARM/Thumb startup instructions of `PES2011.s3e` (entry `0x4a1d2a20`) to WebAssembly, with no JavaScript game logic.
- `start()` stops before the first Airplay call, `s3eMemorySetUserMemMgr` at `0x4a000050`, and returns that guest address.

**Verified**
- Reported by the author of the translation: matches the ARM reference emulator's register and memory results in 128/128 tests, and passes a Chromium smoke test. Those test inputs are not in this repo yet.
- Checked in this repo: the module validates, has no imports, and `tests/smoke.mjs` passes (`start()` returns `0x4a000050`).

**Inputs inspected:** only `PES2011_decoded/` and the original APK. The decoded folder has the compiled engine but no buildable engine source.

## Rules for continuing
- Keep this log updated: what changed, how it was verified, and what is still unverified.
- Keep the readable `.wat` in sync with every `.wasm`, and update `SHA256SUMS.txt`.
- Don't claim something works until there's a test for it.

## 2026-12-18: resumable startup

- Added `resume()` without adding any Wasm imports. It records the `s3eMemorySetUserMemMgr` callback table and translates 38 more guest instructions, ending at the ARM constructor entry `0x4a1d28f0`.
- Kept the runtime registration copy separate from the guest's reset to the default allocator table. Recorded the startup FPSCR write in guest state; this stage does not execute guest floating-point arithmetic.
- Verified 128/128 cases against Unicorn at both checkpoints, comparing CPU state and touched stack/image ranges. The updated smoke tests passed in Node, and both stages passed a Chromium smoke test.
- The next call observed in the reference run is `s3eMallocBase` at `0x4a00004c`. The Wasm does not get there yet. Callback invocation, allocator behavior, game logic beyond the constructor checkpoint, and browser platform services are not implemented.

New analysis inspected only `PES2011_decoded/assets/PES2011.s3e` from source revision `2e4d5c2851d799e3cf3e3c09ee7d8aae0bf85851`.


## 2026-12-18: ARM constructor trace and isolated Wasm heap shim

- Read live `README.md` and `PROGRESS.md` before editing; both matched the previous ZIP byte-for-byte. Used only the `PES2011_decoded/assets/PES2011.s3e` binary as ARM reference input; the alternate JADX decompilation was not used.
- Re-ran Unicorn on the original ARM/Thumb image from `0x4a1d28f0`: it reaches `s3eMallocBase` (`0x4a00004c`) after 1,485 dynamic instructions. At the first import, `r0 = 0x10` (16-byte request). This constructor path has not been translated to Wasm.
- Added a separate bounded 1 MiB Wasm heap shim: 8-byte alignment, bump allocation, first-fit freed-block reuse, mapped guest addresses, and traps for invalid/double frees and exhaustion. It is not wired into the constructor and is not claimed to match the native allocator ABI. Freed blocks are reused whole; splitting and coalescing are not implemented.
- Verified: existing 128-case ARM/Thumb differential checks at the two prior startup checkpoints, new Wasm heap unit tests, existing Node smoke test, and browser Wasm smoke. `README.md` includes commands and the pinned reference input hash.
- Still not playable: no constructor instructions after `0x4a1d28f0` are in Wasm; no real `s3eMallocBase` ABI integration or game graphics/audio/input/filesystem.

## Constructor continuation

- Added `run_constructor()` from `0x4a1d28f0` to the first `s3eMallocBase` call at `0x4a00004c`. The compiled slice covers 247 distinct instructions and 1,447 dynamic instructions on the tested path (1,485 when counted from the beginning of `resume()`). No runtime ARM decoder or imports.
- Fixed the upstream overlap of the third registered callback word and the heap cursor: heap metadata has moved to `0x250058` / `0x25005c`. Callback ABI unchanged.
- Verified 128/128 cases via Wasmtime with an offline Unicorn reference. The call is reached, not implemented. No menu, matches, or browser runtime yet. See `README-CONSTRUCTOR.md`.


## 2026-12-18: continuation attempt and handoff

**Verified**
- Rebuilt the checked-in Wasm from its pinned WAT/config and matching local S3E fixture; rebuilt and checked-in Wasm SHA-256 matched (`69ee7a11cb2a887623481c500b9982dab2743bdcb02f0300526a80edf9541dcb`).
- `constructor/constructor_check.py`: 128/128 cases passed at all three translated checkpoints (CPU/VFP, stack/image writes, and standalone heap smoke).
- `tests/differential.py`: 128/128 reference comparisons passed at both earlier startup checkpoints.
- Node smoke and heap tests passed; the module has zero imports.
- The existing Chromium browser harness is included for local HTTP use; the sandbox could not bind a local HTTP listener, so no Chromium HTTP smoke result is claimed.

**Continuation work and limits**
- Added a browser startup smoke harness and clarified the README. No Wasm binary or WAT instruction changes were made in this continuation; the checksum stays unchanged.
- Static inspection of the stripped ARM library found allocator paths and an OS_DIRECT path to imported `malloc`, but no valid reproducible Airplay/ELF runtime setup was established. These are disassembly observations only, not measured runtime behavior or an implemented allocator.
- No real `s3eMallocBase` integration, further game translation, service port, or playable browser host was completed.

**Status**: Wasm stops at `s3eMallocBase` (`0x4a00004c`). This ZIP is not playable. See `AIRPLAY-NEXT-STEPS.md` for blockers and inputs needed.


## 2026-12-18: continuation attempt — verified stopping point

**Status: not playable.** No additional game instructions were added to the checked-in Wasm in this continuation. The Wasm/WAT still stop at `s3eMallocBase` (`0x4a00004c`) before the first allocation completes; there is no game loop, menu, graphics, audio, controls, saves, or functional browser host.

### Verified in this continuation
- Rebuilt the existing Wasm from the pinned WAT/config and matching local `PES2011.s3e` using `constructor/build.py`.
- `constructor/constructor_check.py`: **128/128** cases passed at the three existing checkpoints; CPU/VFP, stack and image writes agreed, and the existing standalone heap smoke passed. This validates only the translated slice and standalone heap helper.
- `tests/differential.py`: **128/128** ARM-reference comparisons passed at the two earlier translated startup checkpoints. The continuation from the constructor entry to the allocator boundary is not translated Wasm.
- `constructor/smoke.py`, `node tests/smoke.mjs`, and `node tests/heap.mjs` passed. The module has zero Wasm imports.
- Chromium headless loaded an inline copy of the current Wasm, instantiated it with zero imports, and reached the same startup/constructor checkpoints. This was a startup smoke test only—not gameplay, rendering, audio, or controls.
- Added `tests/airplay_allocator_reference.py` with the supplied `constructor/airplay_reference.py` fixture. With matching local binaries, offline Unicorn observed `malloc(0xa00) -> 0x09001008`; the probe also prints several subsequent allocation observations. These are **not** a Wasm comparison or proof of complete malloc/free/realloc behavior.
- An expanded ARM-only trace through known service hooks reached unsupported import slot `0x240` (`s3eDebugAssertShow`): 126,505 dynamic instruction executions, 15,609 static instruction candidates, and 160 hooked service calls. Trace counts are not translated Wasm execution.

### Verification commands
Use matching local game/runtime binaries; copyrighted binaries are not included in this ZIP:

```sh
python3 -m pip install -r constructor/requirements-test.txt
python3 constructor/build.py /path/to/PES2011.s3e
python3 constructor/constructor_check.py prototype/pes2011-startup.wasm /path/to/PES2011.s3e
python3 tests/differential.py /path/to/PES2011.s3e
python3 constructor/smoke.py
node tests/smoke.mjs
node tests/heap.mjs
python3 tests/airplay_allocator_reference.py /path/to/PES2011.s3e /path/to/libpes2011.so
(cd prototype && sha256sum -c SHA256SUMS.txt)
```

The existing `tests/browser-smoke.html` is a fetch/start diagnostic only. Serve over HTTP as described in `README.md`; this continuation's headless Chromium check used inline Wasm and does not establish a playable browser build.

### What blocks completion
- No validated Wasm implementation of the Airplay allocator ABI is wired into the constructor; standalone heap tests do not prove Airplay equivalence.
- Remaining constructor/game code and Airplay imports are not implemented. Graphics, audio, files, input, timing, and saves are not ported.
- There is no playable browser shell or end-to-end gameplay test. Original binaries/assets are not redistributed in this ZIP.
- GitHub access was unavailable in this session, so no remote repository files were changed.

See `AIRPLAY-NEXT-STEPS.md` for required inputs and next work. This ZIP is a research handoff, not a completed or playable game.

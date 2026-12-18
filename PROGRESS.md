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

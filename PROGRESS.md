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

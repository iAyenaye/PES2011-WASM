# Progress log

## 2026-12-18: startup prototype
**Done**
- Translated the first 20 ARM/Thumb startup instructions of `PES2011.s3e` (entry `0x4a1d2a20`) to WebAssembly, with no JavaScript game logic.
- `start()` stops before the first Airplay call, `s3eMemorySetUserMemMgr` at `0x4a000050`, and returns that guest address.

**Verified**
- Reported by the author of the translation: matches the ARM reference emulator's register and memory results in 128/128 tests, and passes a Chromium smoke test. Those test inputs are not in this repo yet.
- Checked in this repo: the module validates, has no imports, and `tests/smoke.mjs` passes (`start()` returns `0x4a000050`).

**Inputs inspected:** only `PES2011_decoded/` and the original APK. The decoded folder has the compiled engine but no buildable engine source.

## Next steps
1. Implement the first Airplay host call (`s3eMemorySetUserMemMgr`) so execution can resume after the boundary.
2. Make `start()` resumable (it currently runs once, then needs a state reset).
3. Translate the code beyond the boundary, in small verified chunks, and keep each chunk's test against the ARM reference emulator.
4. Add the 128-case comparison tests to the repo so others can rerun them.
5. Write browser replacements for the graphics, audio, input and file APIs the game uses.

## Rules for continuing
- Keep this log updated: what changed, how it was verified, and what is still unverified.
- Keep the readable `.wat` in sync with every `.wasm`, and update `SHA256SUMS.txt`.
- Don't claim something works until there's a test for it.

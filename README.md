# PES 2011 → WebAssembly

**Status: startup + standalone heap prototype, not playable.** The translated ARM/Thumb startup runs as a genuine `.wasm` module with zero imports. JavaScript is only used by the test runner to instantiate Wasm and check the result.

## Run and rebuild

```sh
node tests/smoke.mjs
node tests/heap.mjs
wat2wasm prototype/pes2011-startup.wat -o prototype/pes2011-startup.wasm
(cd prototype && sha256sum -c SHA256SUMS.txt)
```

For the reference comparison, install the test dependency and point the runner at your matching `PES2011.s3e` from `PES2011_decoded/assets/` (not included here):

```sh
python3 -m pip install -r tests/requirements.txt
python3 tests/differential.py /path/to/PES2011.s3e
```

The differential runner uses deterministic seed 2011 for 128 cases (five boundary stack pointers plus 123 seeded random pointers). It also runs a 1,485-instruction ARM reference trace from the constructor checkpoint to the first `s3eMallocBase` import; that constructor trace is ARM-only, not compared against Wasm yet. The runner pins the SHA-256 of the input S3E and compares both transitions against Unicorn executing the original ARM/Thumb instructions. The first Airplay call is modeled, not executed in native Airplay.

## Prototype ABI

- `memory` is little endian. At `state_offset` (`0x250000`): 16 ARM registers (`r0`–`r15`), CPSR at `+0x40` and guest FPSCR at `+0x44`.
- Set guest SP before `start()` (suggestion: `initial_sp`). For `start()` and `resume()`, use a word-aligned SP in `0x08000028`–`0x08020000`, with CPSR in little-endian ARM state. `start()` alone still permits the original lower stack bound (`0x08000020`). Initialize the guest register file before each new run.
- `start()` returns `boundary_pc` (`0x4a000050`) before `s3eMemorySetUserMemMgr`. The original `start()` ABI is unchanged. `resume()` is only valid after a successful `start()` and traps on invalid or repeated calls.
- `resume()` models registration by copying three callback addresses to `registered_callbacks_offset` (`0x250048`), then runs the next 38 ARM/Thumb instructions to `continuation_pc` (`0x4a1d28f0`). The callbacks are recorded but not invoked; guest FPSCR is tracked, not applied to Wasm floating-point operations.
- Guest image address `0x4a000000 + n` maps to Wasm memory offset `n`. Guest stack address `0x08000000 + n` maps to `0x230000 + n`. This module seeds only the required literals and data, not a runnable image of the whole game.

## Standalone heap shim (not wired into constructor)

- Exports: `heap_alloc(size)`, `heap_free(ptr)`, and `heap_used()`; the Wasm module still has zero imports.
- Reserves 1 MiB at Wasm offsets `0x300000..0x400000` and maps guest pointers `0x09000000..0x09100000` into that region. Allocations are 8-byte aligned with an 8-byte header, a bounded bump allocator and first-fit freed-block reuse. Freed blocks are reused whole; splitting and adjacent-block coalescing are not implemented. `heap_used()` reports the high-water reserved span including headers, not live payload bytes.
- This is an experimental Wasm-side heap, **not verified as the exact `s3eMallocBase` ABI**, and the constructor does not call it. Run `node tests/heap.mjs` for the heap unit checks; these are not an ARM-vs-Wasm allocator comparison.

## Next milestone

Translate the constructor path from `0x4a1d28f0` and implement heap behavior. The ARM reference reaches `s3eMallocBase` (`0x4a00004c`) after 1,485 dynamic instructions from the constructor checkpoint; the Wasm build still does not execute that constructor path or call the heap shim. Graphics, audio, input, and file APIs are still unported. See [PROGRESS.md](PROGRESS.md).

Unofficial fan and research project, not affiliated with or endorsed by Konami or the PES rights holders. Game code and assets remain the property of their owners; this project does not grant any license to them.

## Browser boot test (new approach)
Besides the hand-translated startup in `prototype/`, `BOOT-TEST.md` describes a second approach: a browser page that runs the **original game engine** by emulating its ARM code (Unicorn.js, itself running as WebAssembly). It starts the engine and reads `package.dz`, then stops at an unimplemented Airplay call. Still not playable. You must supply your own copy of the game files; none are included.

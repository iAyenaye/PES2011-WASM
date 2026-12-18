# PES 2011 → WebAssembly

**Status: startup prototype, not playable.** The translated ARM/Thumb startup runs as a genuine `.wasm` module with zero imports. JavaScript is only used by the test runner to instantiate Wasm and check the result.

## Run and rebuild

```sh
node tests/smoke.mjs
wat2wasm prototype/pes2011-startup.wat -o prototype/pes2011-startup.wasm
(cd prototype && sha256sum -c SHA256SUMS.txt)
```

For the reference comparison, install the test dependency and point the runner at your matching `PES2011.s3e` from `PES2011_decoded/assets/` (not included here):

```sh
python3 -m pip install -r tests/requirements.txt
python3 tests/differential.py /path/to/PES2011.s3e
```

The runner pins the SHA-256 of the input S3E and compares both transitions against Unicorn executing the original ARM/Thumb instructions. The first Airplay call is modeled, not executed in native Airplay.

## Prototype ABI

- `memory` is little endian. At `state_offset` (`0x250000`): 16 ARM registers (`r0`–`r15`), CPSR at `+0x40` and guest FPSCR at `+0x44`.
- Set guest SP before `start()` (suggestion: `initial_sp`). For `start()` and `resume()`, use a word-aligned SP in `0x08000028`–`0x08020000`, with CPSR in little-endian ARM state. `start()` alone still permits the original lower stack bound (`0x08000020`). Initialize the guest register file before each new run.
- `start()` returns `boundary_pc` (`0x4a000050`) before `s3eMemorySetUserMemMgr`. The original `start()` ABI is unchanged. `resume()` is only valid after a successful `start()` and traps on invalid or repeated calls.
- `resume()` models registration by copying three callback addresses to `registered_callbacks_offset` (`0x250048`), then runs the next 38 ARM/Thumb instructions to `continuation_pc` (`0x4a1d28f0`). The callbacks are recorded but not invoked; guest FPSCR is tracked, not applied to Wasm floating-point operations.
- Guest image address `0x4a000000 + n` maps to Wasm memory offset `n`. Guest stack address `0x08000000 + n` maps to `0x230000 + n`. This module seeds only the required literals and data, not a runnable image of the whole game.

## Next milestone

Translate the constructor path from `0x4a1d28f0` and implement heap behavior. The next observed Airplay call on the **reference ARM path** is `s3eMallocBase` (`0x4a00004c`); the Wasm build does not reach it yet. Graphics, audio, input, and file APIs are still unported. See [PROGRESS.md](PROGRESS.md).

Unofficial fan and research project, not affiliated with or endorsed by Konami or the PES rights holders. Game code and assets remain the property of their owners; this project does not grant any license to them.

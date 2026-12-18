# PES 2011 → WebAssembly (work in progress)

An experiment to run **PES 2011 (XE3U)**, an Airplay SDK `.s3e` game for mobile, in the browser by translating its ARM/Thumb code to **WebAssembly**. This repo keeps the progress so the work can continue across sessions and by different people or AIs.

> **Status: early prototype. Not playable.** Only the first ~20 startup instructions are translated.

Source material: [PES-2011-decompile](https://github.com/iAyenaye/PES-2011-decompile) (decoded game and engine files). Related: [Discord](https://discord.gg/tMEt9cnbJ) · [X](https://x.com/iAyenaye/)

## What exists so far
| File | What it is |
|---|---|
| `prototype/pes2011-startup.wasm` | Real WebAssembly (755 bytes, no imports, no JavaScript game logic) |
| `prototype/pes2011-startup.wat` | Readable source with the original ARM/Thumb instructions as comments |
| `prototype/SHA256SUMS.txt` | Checksums |
| `tests/smoke.mjs` | Loads the module and checks that `start()` stops at the boundary |
| `PROGRESS.md` | Log of what's done, what's verified, and the next steps |

It translates the entry at `0x4a1d2a20` and stops at `0x4a000050` (`s3eMemorySetUserMemMgr`), just before the first Airplay call. It is **not resumable** yet.

## Try it
```
node tests/smoke.mjs
```

## Memory ABI (little endian)
- Guest register state lives at `0x250000`: `r0..r15`, then CPSR
- Seed the guest stack pointer in `[0x08000020, 0x08020000]` (4-byte aligned), plus LR and any initial registers
- Wasm memory offset = guest image address − `0x4a000000`, or guest stack address − `0x08000000` + `0x230000`
- Exports: `memory`, `state_offset`, `initial_sp` (suggested, not preset), `boundary_pc`, `start()`
- Calling `start()` twice requires resetting the state first

## Where this is going
Run `PES2011.s3e` in a browser. That needs the Airplay host calls implemented (starting with `s3eMemorySetUserMemMgr`), the rest of the code translated, and browser replacements for graphics, audio, input and file APIs. See [`PROGRESS.md`](PROGRESS.md).

## Disclaimer
Unofficial fan and research project, not affiliated with or endorsed by Konami or the PES rights holders. Game code and assets remain the property of their owners; this repo does not grant any license to them.

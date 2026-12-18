# Airplay / browser continuation: blockers and next work

## Verified stopping point
The current Wasm translates startup through the constructor and stops at the imported `s3eMallocBase` entry (`0x4a00004c`). A separate, unit-tested 1 MiB Wasm bump/free-list shim is **not** wired to that import and is **not** verified against the Airplay allocator ABI. Its test is not an allocator integration test.

## Static disassembly findings (not runtime-verified)
The linked ARM Thumb allocator body is at ELF VMA `0x40fe8`; a pointer table word at `0x216e0` contains `0x40fe9`. The routine uses `r0` for requested size/return value. Static analysis shows allocator routes through a custom heap path (`0x2224c`), stack-allocation path, and OS_DIRECT path that reaches imported `malloc` through `0x41084 → 0x416e4 → PLT 0xa054`. An initializer at `0x40db4` reads `MemSize%d` / `MemFlags%d`; heap zero gets a `0x300000` size default if configured size is nonpositive. Registration code at `0x40d08` passes malloc/free/realloc entries onward. These are static disassembly observations only; callback semantics, runtime state, and allocator behavior remain unverified.

## Blockers
1. **Allocator/runtime:** the available material includes compiled ARM binaries, not buildable Airplay/game source. The stripped `libpes2011.so` needs a reproducible Android/Airplay loader, relocation, import, and initialization environment before it can be used as a reliable allocator oracle. No allocator run was validated.
2. **Engine translation:** nearly all game instructions after the constructor boundary are still absent from Wasm.
3. **Services:** game-facing file/resource, graphics, audio, input, clock/timing, and save APIs are not ported.
4. **Browser host:** the included HTML only tests startup. No canvas/WebGL, sound, control, or frame-driving host exists.
5. **Content/rights:** game assets are not included. The original binaries/assets are deliberately not redistributed in this ZIP.

## Needed to proceed
- Preferably legally usable buildable game/Airplay source, symbols/maps, and service API documentation. The decompile currently available is wrappers/compiled binaries, not source that can simply be compiled to Wasm.
- Otherwise, a reproducible initialized ARM reference environment for the exact matching S3E and `libpes2011.so`, including import behavior and valid test cases.
- A lawful test-data package and authorization for any assets used locally.

## Next sequence
1. Reproduce loader/relocation/import behavior; validate the real allocator contract (malloc/free/realloc, errors, state) against ARM; only then wire a Wasm implementation.
2. Translate real game initialization/control flow with checkpoint comparisons of registers, flags, stack, and memory.
3. Port and test files/resources, graphics, audio, input, timing, and saves.
4. Add the permitted minimal browser host and test controls/render/audio in Chromium. Only call the result playable after it demonstrably runs.

The commands in `README.md` verify only the present startup slice and standalone heap prototype.


## 2026-12-18 continuation findings

No new Wasm game instructions or service ABI were added. A reference trace through known service hooks reaches unsupported import slot `0x240` (`s3eDebugAssertShow`); its 126,505 dynamic instruction executions, 15,609 static candidates, and 160 known-hook calls are ARM analysis only. The new allocator probe observes the first constructor allocation result (`malloc(0xa00) -> 0x09001008`) with the matching local binaries, but does not establish full allocator semantics or Wasm parity.

### Required to continue
1. A reproducible Airplay/Android runtime initialization or authoritative ABI/source documentation for allocator registration, callbacks, memory layout, and service semantics; the stripped binaries and fixture do not establish the complete runtime contract.
2. A legally obtained matching game-data/assets package for local end-to-end work (not bundled here).
3. Incremental translation/reconstruction of the rest of the engine/platform code, validated at each supported boundary. The trace is a map, not a translation.
4. Browser host bindings for canvas/WebGL, audio, input, storage/saves, timing, and package/filesystem access, followed by real browser gameplay tests. Minimal JS may host Wasm; game logic remains Wasm.

The current archive is not playable. Run the commands in `PROGRESS.md` to reproduce the verified stopping point and bounded allocator observation.

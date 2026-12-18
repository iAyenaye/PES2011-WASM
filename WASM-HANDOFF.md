# Native Wasm checkpoint: first Airplay malloc return

**Not playable.** The checked-in prototype is unchanged. The opt-in build adds `return_first_malloc`, a single-call Wasm reconstruction that advances from `0x4a00004c` (`s3eMallocBase`) to `0x4a139cf8`, with `r0 = 0x09001008`. It does not run the caller's next instruction. There are no host imports, no JavaScript game logic, and no emulator in the module. Unicorn is only the offline comparison oracle.

## Reproduce

Use `assets/PES2011.s3e` and `lib/armeabi/libpes2011.so` from a matching, legally obtained APK. The loaders verify their hashes. Keep these inputs and experimental build output out of Git.

```sh
python -m pip install -r constructor/requirements-test.txt
python constructor/build.py /path/PES2011.s3e --out /tmp/pes-wasm
python constructor/first_malloc.py /tmp/pes-wasm/pes2011-startup.wat /tmp/pes-wasm/first-malloc.wasm
python constructor/check_first_malloc.py /path/PES2011.s3e /path/libpes2011.so /tmp/pes-wasm/pes2011-startup.wat
```

The test runs `start → resume → run_constructor → return_first_malloc`, compares registers, status flags, VFP, full stack and heap with the seeded reference, and rejects premature calls, unexpected sizes and replay. This is one `0xa00` allocation on a pinned initial stack and arena, not a general allocator. It does not model Airplay globals or callbacks and must not be mixed with the independent heap diagnostic exports.

## Continue here

1. Capture the path, branch targets and literal reads after `0x4a139cf8` with `constructor/airplay_reference.py`. Stop at the next external service.
2. Extend `constructor/lift_constructor.py` to lower that slice at build time and add a differential check of state and guest writes at the new boundary.
3. Replace this fixed-case malloc model with validated allocator semantics before accepting additional allocations, frees, or callbacks. The game loop, rendering, audio, input, saves and browser integration are still unported.

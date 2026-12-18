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

## Latest checkpoint: second malloc call

The optional continuation now translates 30 ARM/Thumb instructions after `0x4a139cf8`. It initializes part of the first allocated object, updates a game-image global, and stops at the next `s3eMallocBase` call (`PC 0x4a00004c`, `r0 = 0x10`, `LR = 0x4a05f248`). The first allocator model deliberately rejects this second call. No new native services are modeled. `post_malloc_cfg.json` is the pinned trace and 28 image-byte read offsets, not a general control-flow recovery; the lift traps on unobserved paths.

After generating the baseline as above:

```sh
python constructor/post_malloc.py /path/PES2011.s3e /tmp/pes-wasm/pes2011-startup.wat /tmp/pes-wasm/second-malloc.wasm
python constructor/check_first_malloc.py /path/PES2011.s3e /path/libpes2011.so /tmp/pes-wasm/pes2011-startup.wat --continuation
```

In the Wasm, call `run_post_malloc` after `return_first_malloc`. The next task is to compare the original allocator across both requests in the same seeded arena, then replace the first-call-only model with a validated service before resuming at `0x4a05f248`. Do not reuse the standalone heap shim as evidence of matching Airplay behavior. Still not playable.

# Progress log

## Resume here — first startup realloc and caller writeback verified

**Handoff branch:** `wasm/handoff-verified-setup` (documentation-only updates from the tested code checkpoint). Start a new task branch from its current HEAD; see [NEXT-AI.md](NEXT-AI.md#start-here). This handoff updated documentation only; the runtime tests below are inherited results, not rerun here.

**Tested code:** `51c3e4c4953a50a4087ee3dc74b315ba7b234748`. The latest handoff-only documentation update does not change this tested code or claim new runtime tests. This code checkpoint was based on `wasm/allocator-startup-from-fresh` at `6fac6e5a015ce4c5d905d74f7ef2dd4787e80981`. Handoff commits do not change tested code. See [NEXT-AI.md](NEXT-AI.md#start-here) for pinned fixture paths, test setup, and the implementation map. Run the three realloc-checkpoint commands below **in addition to** the historical shell gate, which predates `--through-realloc`.

**Reproduce from the repository root** with local copies of the pinned original fixtures, Python and Node:

```bash
export S3E=/path/to/PES2011.s3e LIBPES=/path/to/libpes2011.so
printf '%s  %s\n' fa565f26029eb91b61f86376bdcd6337835e0c4e8c849ab07ebb61a79823130e "$S3E" f1be49552dab203e6266d35aad4a9189be489d551ae9a79111b7262c57fc12e3 "$LIBPES" | sha256sum -c -
python3 -m pip install -r constructor/requirements-test.txt
python3 constructor/arena_startup_diff.py "$S3E" "$LIBPES"  # unchanged default stop before realloc
python3 constructor/trace_startup_realloc.py "$S3E" "$LIBPES"
python3 constructor/arena_startup_diff.py "$S3E" "$LIBPES" --through-realloc
```

**ARM reference:** At `0x4a000054`, `r0=0`, `r1=0xc`, `r2=0x4a000054`, `r3=4`, `SP=0x0801ef90`, `LR=0x4a0c7a67`. The existing direct fixture binding enters Thumb at `0x010411c9`, not via Android's import resolver. The observed null-pointer path reaches the native allocator and returns `0x0a001dc0` at Thumb PC `0x4a0c7a66`; no further host dependency occurs through this call and writeback. The allocator stores `0x0a001dc8`, `0x11` and `0x2ff5d1` at `0x0a00102c`, `0x0a001dbc` and `0x0a001dcc`, respectively. By caller checkpoint `0x4a139d24`, the caller has stored the new pointer at `0x0a001da8`, `0x0a0013a8` into the new buffer, and count `1` at `0x0a001dac`.

**Wasm differential:** One fresh Wasmtime instance runs the native initializer, both startup allocations (`0xa00`, `0x10`), the real translated realloc path, and the caller writeback. There is no injected return, ARM memory snapshot, or seeded allocator metadata. The opt-in test checks the three new PCs, `r0`–`r3`, SP and LR, and 3,182,616 bytes of readable backing and selected allocator globals at each new checkpoint. The default fixture test still stops before realloc. The checked-in prototype is unchanged.

**Previously reported passed at the tested code checkpoint** (not rerun for this docs-only handoff): the unchanged stop-before baseline (before tracing) and the stop-before regression on that checkpoint; standalone ARM trace; `--through-realloc`; `--init-only`; `python3 constructor/default_malloc_diff.py "$S3E" "$LIBPES"`; and the documented shell gate below (fixture/build hashes, byte-identical prototype, both startup differential suites, both first-malloc modes, seeded allocator, all instruction checks, Python and Node smoke/heap tests, allocator reference, all three original ARM trace modes). The shell gate used the pinned test packages from pre-staged wheels instead of rerunning its install line.

**Failed:** No failures were reported in the prior runtime-test session. **Not rerun for this docs-only handoff:** runtime tests. **Not run / unverified:** `run-pes-gate.sh` is absent; no browser or gameplay test; no Android import resolver, general realloc behavior (including non-null inputs), or Wasm execution beyond `0x4a139d24` is verified.

**One next action:** Continue the same ARM/Wasm startup differential from `0x4a139d24` through the next `s3eMallocBase` request (observed on ARM as `0x90`), keeping the realloc checkpoints as regressions.

## Prior checkpoint — fresh Wasm arena startup differential passed

**Checkpoint:** Continuation branch `wasm/allocator-startup-from-fresh`, based directly on imported `wasm/allocator-default-path` commit `fc732b675e4424cd467cc2ef59cc720605bce8bf`. Confirm the exact current revision with `git rev-parse HEAD`.

**Reproduce** with the pinned original `PES2011.s3e` (SHA-256 `fa565f26029eb91b61f86376bdcd6337835e0c4e8c849ab07ebb61a79823130e`), `libpes2011.so` (SHA-256 `f1be49552dab203e6266d35aad4a9189be489d551ae9a79111b7262c57fc12e3`), and the dependencies pinned in `constructor/requirements-test.txt`:

```bash
export S3E=/path/to/PES2011.s3e LIBPES=/path/to/libpes2011.so
printf '%s  %s\n' fa565f26029eb91b61f86376bdcd6337835e0c4e8c849ab07ebb61a79823130e "$S3E" f1be49552dab203e6266d35aad4a9189be489d551ae9a79111b7262c57fc12e3 "$LIBPES" | sha256sum -c -
python3 -m pip install -r constructor/requirements-test.txt
python3 constructor/arena_startup_diff.py "$S3E" "$LIBPES"
```

**Verified:** The runnable test traces the unseeded ARM initializer and both startup allocations for reference, then starts an independent, fresh Wasm instance. Wasm receives the pinned image/library and boundary stack/CPU setup; host callbacks provide/protect the `valloc` backing pages. It neither loads an ARM snapshot nor seeds allocator metadata. At initializer return and after each allocation it compares the arena root, return value and 3,182,616 bytes of readable library/arena state against ARM. The arena root is `0x0a001000`; `malloc(0xa00)` returns `0x0a0013a0` and `malloc(0x10)` returns `0x0a001da8`. The same Wasm instance stops before executing `s3eReallocBase` (`0x4a000054`). Detailed output was recorded in `fresh-arena-test.log`.

**Regression status:** The existing documented shell regression gate passed, with the pinned packages provided from `requirements-test.txt` rather than rerunning its package-install line. The existing isolated `python3 constructor/default_malloc_diff.py "$S3E" "$LIBPES"` test passed and remains unchanged as a regression. The gate covered build/checksums, prior startup/constructor, seeded allocator and instruction checks, Node smoke/heap, ARM allocator reference, and all three ARM startup-trace modes. `run-pes-gate.sh` is absent from this checkout and was not run. No browser/gameplay claim.

**One next action:** Trace and implement `s3eReallocBase` from the verified `0x4a000054` boundary, then add its differential separately without moving this test past its current stop.

## 2026-12-18: native arena reference verified, Wasm integration incomplete

**Checkpoint:** `wasm/arena-startup`, the commit containing this block (`git rev-parse HEAD`); verified parent `1195c21cfba8cfc8d772381a45a372770a488c12` (`wasm/static-discovery`). The default prototype and seeded allocator regression are unchanged. This is an ARM reference checkpoint, not an integrated Wasm milestone.

**One next action:** Lift and differential-test the observed default allocator path starting at Thumb `0x0102224c` (the uncovered target of `0x01041024`), using allocator state produced by the ARM initializer as an *isolated test input*. Keep that test distinct from fresh Wasm startup; the actual initializer must subsequently produce the state in the same Wasm instance. Do not redirect startup to the already lifted alternate/seeded case.

**What the trace proves**

- The old `arm_instance()` calls `seed_arena()` before the game runs; it writes the alternate arena pointer at `0x01075b98` and four arena words in the synthetic heap. `boot()` fakes the return from `s3eMemorySetUserMemMgr` (`0x4a000050`). The new trace uses the same loader with `seeded=False`, executes the registration leaf (`0x01040d6c`), and checks the callback words. Registration alone leaves the arena empty: `malloc(0xa00)` takes the null-arena branch at `0x01041040` and stops at an unresolved error-path `__aeabi_ldivmod` call.
- The native memory-init BL at ELF virtual offset `0x34272` enters `0x40db4`, the `MemSize%d`/`MemFlags%d` lead. The ARM harness maps this ELF at `0x01000000`; instruction PCs are canonical even addresses, and the Thumb entry passed to Unicorn is `0x01040db5`. This begins at an observed native call site and stops on its return before running the S3E entry. It does **not** emulate a full Android/JNI boot or prove the complete Android import resolver. The game malloc import uses the pinned harness's direct binding.
- Without host input, the first unresolved call is `valloc(0x305000)` at `0x0100a414` (LR `0x01041731`). The full reference run uses the native defaults (no injected configuration), deterministic zero-filled mapped backing, real Unicorn page protection for guard pages, separate libc scratch allocation/free, and the observed ARM EABI decimal arithmetic. It never writes arena metadata from the harness. The guest store at `0x010407de` publishes the primary root `0x0a001000` in `0x01075b94`; the alternate slot stays zero. Native init also provisions a secondary region; both game allocations use heap index 0 and the same primary allocator state.
- Observed sequence after initialization: real callback registration; `malloc(0xa00)` → `0x0a0013a0`; `malloc(0x10)` → `0x0a001da8`; stop before `s3eReallocBase` (`0x4a000054`). The test checks call order, the returned guest pointers, primary root, selected index and chunk headers; it prints the heap-prefix digest after initialization and each allocation.
- **First missing edge in the existing Wasm allocator:** the true initialized state takes the BL at `0x01041024` to `0x0102224c`. The current allocator config omits that target and the generated lift traps on unlifted control flow. The initializer is also not lifted or wired up. The new test proves the ARM behavior and checks the missing edge in the current configuration; it does not claim a Wasm runtime comparison. Realloc wasn't executed or implemented.

**Reproduce from the repository root.** Use only local copies of `PES2011_decoded/assets/PES2011.s3e` and `PES2011_decoded/lib/armeabi/libpes2011.so` from [PES-2011-decompile](https://github.com/iAyenaye/PES-2011-decompile/tree/2e4d5c2851d799e3cf3e3c09ee7d8aae0bf85851). Set `S3E` and `LIBPES` to absolute paths to those files. Use Python (with the versions in `constructor/requirements-test.txt`), Node, and `sha256sum`. Keep build outputs under the temporary directory; the allocator build embeds original library bytes.

```sh
set -e
: "${S3E:?set absolute path to PES2011.s3e}" "${LIBPES:?set absolute path to libpes2011.so}"
python3 -m pip install -r constructor/requirements-test.txt
printf '%s  %s\n' fa565f26029eb91b61f86376bdcd6337835e0c4e8c849ab07ebb61a79823130e "$S3E" \
  f1be49552dab203e6266d35aad4a9189be489d551ae9a79111b7262c57fc12e3 "$LIBPES" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 constructor/build.py "$S3E" --out "$work/startup"
(cd prototype && sha256sum -c SHA256SUMS.txt)
(cd "$work/startup" && sha256sum -c SHA256SUMS.txt)
for f in pes2011-startup.wasm pes2011-startup.wat SHA256SUMS.txt; do
  cmp "prototype/$f" "$work/startup/$f"
done
python3 constructor/real_malloc.py "$LIBPES" "$work/startup/pes2011-startup.wat" "$work/allocator"
(cd "$work/allocator" && sha256sum -c SHA256SUMS.txt)
python3 constructor/constructor_check.py "$work/startup/pes2011-startup.wasm" "$S3E"
python3 tests/differential.py "$S3E"  # runs tests/compare.mjs in Node
python3 constructor/check_first_malloc.py "$S3E" "$LIBPES" "$work/startup/pes2011-startup.wat"
python3 constructor/check_first_malloc.py "$S3E" "$LIBPES" "$work/startup/pes2011-startup.wat" --continuation
python3 constructor/check_real_malloc.py "$S3E" "$LIBPES" "$work/allocator/allocator.wasm"
python3 constructor/instruction_check.py "$S3E" --cfg constructor/constructor_cfg.json
python3 constructor/instruction_check.py "$S3E" --cfg constructor/post_malloc_cfg.json
python3 constructor/instruction_check.py "$S3E" --runtime "$LIBPES" --cfg "$work/allocator/allocator_cfg.json"
python3 constructor/smoke.py
node tests/smoke.mjs
node tests/heap.mjs
python3 tests/airplay_allocator_reference.py "$S3E" "$LIBPES"
for mode in first-import without-init full; do
  python3 constructor/trace_arena_startup.py "$S3E" "$LIBPES" "$mode"
done
```

**Gate results:** Passed at the pinned baseline and this checkpoint: fixture and build checksums, byte-identical prototype rebuild, both 128-case startup differential suites, both first-malloc modes, ten seeded real-malloc comparisons, instruction check for all three configs, Node tests (including the differential driver), and the constructor/seeded ARM smoke checks. Passed at this checkpoint: all three modes of the new unseeded ARM trace. Failed: none in the gate. Not run: fresh-instance integrated ARM-vs-Wasm startup (not implemented); no rendered-frame, browser interaction, or gameplay check.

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


## 2026-12-18: per-instruction differential test; fixed a latent `lsls` carry bug

Inputs: `PES2011_decoded/assets/PES2011.s3e` and `lib/armeabi/libpes2011.so` from `iAyenaye/PES-2011-decompile` @ `2e4d5c2` (hashes pinned by the existing loaders). Built on top of `origin/main` @ `2614333` (the first/second-malloc checkpoints from the previous continuation are untouched).

**Found and fixed**
- The checkpoint tests (128 cases) vary the stack pointer and scratch registers, but the constructor recomputes almost every value from constants, so data-dependent behavior was effectively tested at one data point. A new per-instruction test found a real miscompile: flag-setting `lsls #1` computed carry from bit 30 instead of bit 31. It was wrong in ~2/3 of random states (e.g. `lsls r5, r5, #1` at `0x4a12b25c`). The traced path never consumes that carry, so the checkpoints could not see it. Carry is now computed for any immediate `lsl/lsr/asr` shift.
- Rebuilt `prototype/` accordingly. The only generated-code changes are that carry expression and a new `$ld8` helper (unused by the current slices); checksums updated.

**Added**
- `constructor/instruction_check.py`: lowers every non-branch instruction of a slice on its own, runs it from randomized register/NZCV/VFP/stack states under wasmtime, and compares registers, NZCV, FPSCR (VFP ops), all 32 S registers and the whole stack against one real instruction executed in Unicorn. It also generates every immediate flag-setting `lsls/lsrs/asrs` amount in Thumb and ARM encodings.
- Lifter: `lower()`/`control()` hoisted to module level (no output change; verified byte-identical before any semantic edit). New lowering: `ldrb`, conditions `hi/ls/gt`, `lsrs/asrs`, flag-setting `ands/orrs/bics` (16-bit Thumb register forms only). Forms whose flag semantics are not lowered (ARM-mode flag-setting logicals, shifter-carry `movs`, writeback/post-indexed addressing, flag-setting register shifts) now assert at lift time instead of producing silently wrong code. The other continuation's `strb` lowering is unchanged.

**Verified** (all with the real binaries)
- `instruction_check.py` on `constructor_cfg.json`: 367 distinct instruction forms, 25,152 randomized executions, 0 failures, 0 unsupported. On `post_malloc_cfg.json`: 213 forms, 13,696 executions, 0 failures. Mutation check: with the old carry line restored, the test fails on `lsls r5, r5, #1`.
- After the rebuild: `constructor_check.py` 128/128, `tests/differential.py` 128/128, `node tests/smoke.mjs`, `node tests/heap.mjs`, `constructor/smoke.py`, `tests/airplay_allocator_reference.py`, and the previous continuation's `check_first_malloc.py` (first malloc and `--continuation`) all pass.

**Not covered / unverified**
- Branches, calls and returns are not covered by the per-instruction test (46 + 8 control-flow instructions). Instructions that live in `libpes2011.so` are not covered either, because the Wasm memory map does not map the library yet.
- VFP operations are tested with finite values and default rounding only; NaN/denormal/rounding-mode behavior is not claimed.
- Nothing new is translated: the Wasm still stops at the same boundaries and is not playable.

```sh
python3 constructor/instruction_check.py /path/PES2011.s3e                      # constructor slice
python3 constructor/instruction_check.py /path/PES2011.s3e --cfg constructor/post_malloc_cfg.json
```

**Next:** map `libpes2011.so` into the Wasm memory model so the real allocator body (71 instructions in `0x1040fe8..0x1041082`) can be lifted and covered by this test, then continue past `s3eReallocBase` (`0x4a000054`, reached after two `malloc` calls in the ARM reference trace with only `malloc` hooked).

## 2026-12-18: opt-in lift of the Airplay allocator's seeded-arena path

**Verified**
- The local build statically decodes the pinned `libpes2011.so` region `0x01040fe8..0x01041082` (71 Thumb instructions), uses the existing Wasm lowerer, and maps the library at guest `0x01000000` to Wasm offset `0x260000`. The resulting module has zero imports. Capstone, Wasmtime and the Unicorn reference are offline build/test tools, not part of the port's runtime.
- `instruction_check.py` on the generated allocator config (plus its built-in synthetic cases): 258 distinct forms, 16,576 randomized executions, zero failures or unsupported forms. This check excludes control flow (10 allocator instructions); it does not replace the end-to-end check.
- `check_real_malloc.py` ran ten consecutive sizes (`0xa00`, `0x10`, `0x90`, `0x2c`, `0x18`, `8`, `0`, `1`, `3`, `4`) in one seeded arena and matched the original ARM CPU/VFP state, stack, heap and library after each call. An oversized request trapped at an unlifted exit.
- The default prototype rebuilt byte-for-byte against Claude's baseline. Both startup differential suites passed 128/128, both `check_first_malloc.py` modes passed, Node startup and heap smoke passed, and both existing instruction configs passed. Both sets of WAT/Wasm checksums verified.

**Reproduce** (use local copies of the pinned originals; allocator build artifacts contain original library bytes and must not be committed):

```sh
python -m pip install -r constructor/requirements-test.txt
python constructor/build.py "$S3E" --out /tmp/pes-startup
python constructor/real_malloc.py "$LIBPES" /tmp/pes-startup/pes2011-startup.wat /tmp/pes-allocator
(cd /tmp/pes-allocator && sha256sum -c SHA256SUMS.txt)
python constructor/instruction_check.py "$S3E" --runtime "$LIBPES" --cfg /tmp/pes-allocator/allocator_cfg.json
python constructor/check_real_malloc.py "$S3E" "$LIBPES" /tmp/pes-allocator/allocator.wasm
```

**Not verified / next:** This is a standalone allocator harness; game startup still uses the old checkpoint path. The library mapping is for one pinned ELF and only resolves `R_ARM_RELATIVE`, not general Android dynamic linking. The rest of malloc, realloc, free, and platform services are not translated here. Wire the tested malloc body into startup and check both real calls in one arena before attempting to pass `s3eReallocBase` (`0x4a000054`). The bounded static decoder is not a general ARM/Thumb function lifter. No browser/gameplay claim.
